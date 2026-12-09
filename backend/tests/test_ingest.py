"""Unit tests for app.services.ingest. Run from backend/:  python -m pytest tests/test_ingest.py"""

import io

import pytest
from openpyxl import Workbook

from app.services.ingest import IngestFileError, IngestSettings, parse_and_validate

# Hebrew sample posts, written as escapes so the source file stays English-only.
HEBREW_GREETING = "\u05e9\u05dc\u05d5\u05dd \u05dc\u05db\u05d5\u05dc\u05dd"  # "Hello everyone"
HEBREW_NEW_SALE = "\u05de\u05d1\u05e6\u05e2 \u05d7\u05d3\u05e9!"  # "New sale!"
HEBREW_WEEKEND_SALE = "\u05de\u05d1\u05e6\u05e2 \u05e1\u05d5\u05e3 \u05e9\u05d1\u05d5\u05e2"  # "Weekend sale"


def make_xlsx(rows: list[list[object]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


# ---------------------------------------------------------------- happy paths


def test_basic_csv():
    report = parse_and_validate(b"text,date\nHello world,2025-01-01\nSecond post,\n", "posts.csv")
    assert report.file_format == "csv"
    assert [r.text for r in report.valid_rows] == ["Hello world", "Second post"]
    assert report.valid_rows[0].row_number == 2
    assert report.valid_rows[0].metadata == {"date": "2025-01-01"}
    assert report.valid_rows[1].metadata == {}  # empty cells are not kept
    assert report.issues == []


def test_hebrew_utf8_with_bom_and_quoted_multiline():
    post = f"{HEBREW_GREETING},\n{HEBREW_NEW_SALE}"
    data = f'\ufefftext,likes\n"{post}",12\n'.encode()  # \ufeff = the BOM Excel adds to "CSV UTF-8"
    report = parse_and_validate(data, "posts.csv")
    assert report.valid_rows[0].text == post
    assert report.valid_rows[0].metadata == {"likes": "12"}


def test_hebrew_cp1255_csv_from_excel():
    data = f"text\n{HEBREW_WEEKEND_SALE}\n".encode("cp1255")
    report = parse_and_validate(data, "posts.csv")
    assert report.valid_rows[0].text == HEBREW_WEEKEND_SALE


def test_semicolon_delimiter_with_commas_inside_posts():
    report = parse_and_validate(b"date;text\n2025-01-01;Hi, friends, sale today\n", "posts.csv")
    assert report.valid_rows[0].text == "Hi, friends, sale today"
    assert report.valid_rows[0].metadata == {"date": "2025-01-01"}


def test_header_is_case_and_space_insensitive_and_text_can_be_any_column():
    report = parse_and_validate(b"Likes, TEXT \n5,Post\n", "posts.csv")
    assert report.valid_rows[0].text == "Post"
    assert report.valid_rows[0].metadata == {"likes": "5"}


def test_xlsx_first_sheet_and_cell_types():
    data = make_xlsx([["text", "likes", "posted_at"], ["Excel post", 12.0, None], [None, 3, None]])
    report = parse_and_validate(data, "posts.xlsx")
    assert report.file_format == "xlsx"
    assert report.valid_rows[0].text == "Excel post"
    assert report.valid_rows[0].metadata == {"likes": "12"}
    assert report.counts["empty_text"] == 1


def test_xlsx_detected_by_content_even_without_extension():
    report = parse_and_validate(make_xlsx([["text"], ["Hi"]]), "upload")
    assert report.file_format == "xlsx"


# ---------------------------------------------------------------- row issues


def test_mixed_file_returns_summary_counts():
    data = (
        "text\n"
        "Good post\n"
        "   \n"  # whitespace-only line in a 1-column file = blank line -> ignored, not counted
        "\n"  # blank line -> ignored, not counted
        f"{'x' * 30}\n"  # too long with max_post_chars=20
        "good   POST\n"  # duplicate of row 2 (case and spaces ignored)
        "Another good one\n"
    ).encode()
    report = parse_and_validate(data, "posts.csv", IngestSettings(max_post_chars=20))
    assert report.counts == {
        "total": 4,
        "valid": 2,
        "empty_text": 0,
        "too_long": 1,
        "duplicate": 1,
        "inserted": 2,
    }
    duplicate = next(i for i in report.issues if i.code == "duplicate")
    assert duplicate.row_number == 6 and "row 2" in duplicate.message


def test_empty_text_with_other_columns_is_reported():
    report = parse_and_validate(b"text,likes\n,40\nReal post,1\n", "posts.csv")
    assert report.counts["empty_text"] == 1
    assert report.issues[0].row_number == 2
    assert report.issues[0].blocking is False


def test_row_numbers_account_for_blank_lines_before_header():
    report = parse_and_validate(b"\n\ntext\nFirst\n", "posts.csv")
    assert report.valid_rows[0].row_number == 4


def test_strict_mode_inserts_nothing_when_a_row_is_blocking():
    data = f"text\nok\n{'y' * 50}\n".encode()
    strict = parse_and_validate(data, "p.csv", IngestSettings(max_post_chars=10, reject_on_errors=True))
    assert strict.rejected is True
    assert strict.rows_to_insert == []
    assert strict.counts["valid"] == 1 and strict.counts["inserted"] == 0

    lenient = parse_and_validate(data, "p.csv", IngestSettings(max_post_chars=10))
    assert lenient.rejected is False
    assert [r.text for r in lenient.rows_to_insert] == ["ok"]


def test_strict_mode_ignores_non_blocking_issues():
    data = b"text\nok\nok\n\n"
    report = parse_and_validate(data, "p.csv", IngestSettings(reject_on_errors=True))
    assert report.rejected is False
    assert report.counts["duplicate"] == 1


def test_report_serializes_to_json_for_the_api():
    report = parse_and_validate(b"text\nHi\n", "p.csv")
    payload = report.model_dump()
    assert payload["counts"]["valid"] == 1
    assert payload["valid_rows"][0] == {"row_number": 2, "text": "Hi", "metadata": {}}


# ---------------------------------------------------------------- file errors


@pytest.mark.parametrize(
    ("data", "filename", "code"),
    [
        (b"", "p.csv", "empty_file"),
        (b"\n\n", "p.csv", "empty_file"),
        (b"title,date\nHello,2025\n", "p.csv", "missing_text_column"),
        (b"text\n\n", "p.csv", "no_rows"),
        (b"text\nhi\n", "p.pdf", "unsupported_format"),
        (b"\xd0\xcf\x11\xe0rest", "old.xls", "unsupported_format"),
        (b"not really excel", "fake.xlsx", "invalid_xlsx"),
        (b"PK\x03\x04broken zip", "broken.xlsx", "invalid_xlsx"),
    ],
)
def test_file_level_errors(data, filename, code):
    with pytest.raises(IngestFileError) as exc_info:
        parse_and_validate(data, filename)
    assert exc_info.value.code == code


def test_file_too_large():
    with pytest.raises(IngestFileError) as exc_info:
        parse_and_validate(b"text\n" + b"a" * 200, "p.csv", IngestSettings(max_file_bytes=100))
    assert exc_info.value.code == "file_too_large"


def test_too_many_rows():
    data = ("text\n" + "".join(f"post {i}\n" for i in range(11))).encode()
    with pytest.raises(IngestFileError) as exc_info:
        parse_and_validate(data, "p.csv", IngestSettings(max_rows=10))
    assert exc_info.value.code == "too_many_rows"


def test_missing_text_column_message_lists_found_columns():
    with pytest.raises(IngestFileError) as exc_info:
        parse_and_validate(b"Post,Date\nhi,1\n", "p.csv")
    assert "post, date" in exc_info.value.message
    