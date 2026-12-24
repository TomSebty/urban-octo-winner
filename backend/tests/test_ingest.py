"""Unit tests for app.services.ingest. Run from backend/:  python -m pytest tests/test_ingest.py"""

import io
import re
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook

from app.services import ingest
from app.services.ingest import IngestFileError, IngestSettings, check_rows, parse_and_validate, parse_file

# Hebrew sample posts, written as escapes so the source file stays English-only.
HEBREW_GREETING = "\u05e9\u05dc\u05d5\u05dd \u05dc\u05db\u05d5\u05dc\u05dd"  # "Hello everyone"
HEBREW_NEW_SALE = "\u05de\u05d1\u05e6\u05e2 \u05d7\u05d3\u05e9!"  # "New sale!"
HEBREW_WEEKEND_SALE = "\u05de\u05d1\u05e6\u05e2 \u05e1\u05d5\u05e3 \u05e9\u05d1\u05d5\u05e2"  # "Weekend sale"
# "Good morning! Today's bread is already on the shelf." - the fourth post in the sample workbook.
HEBREW_BREAD_POST = (
    "\u05d1\u05d5\u05e7\u05e8 \u05d8\u05d5\u05d1! \u05d4\u05dc\u05d7\u05dd \u05e9\u05dc "
    "\u05d4\u05d9\u05d5\u05dd \u05db\u05d1\u05e8 \u05e2\u05dc \u05d4\u05de\u05d3\u05e3."
)

# Six posts with a date, a number and a platform. Saved by LibreOffice, not by openpyxl, so it is
# laid out the way a spreadsheet program does it: the texts sit in a shared table, dates are
# date cells, and the sheet states its own size.
SAMPLE_XLSX = Path(__file__).parent / "data" / "sample_past_posts.xlsx"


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


def test_sample_workbook_saved_by_a_spreadsheet_program():
    report = parse_and_validate(SAMPLE_XLSX.read_bytes(), SAMPLE_XLSX.name)
    assert (report.file_format, report.total_rows, report.issues) == ("xlsx", 6, [])
    first, fourth = report.valid_rows[0], report.valid_rows[3]
    assert first.text == "Fresh sourdough is out of the oven. Come and get it while it is warm!"
    assert first.metadata == {"date": "2025-03-02T00:00:00", "likes": "124", "platform": "instagram"}
    assert (fourth.row_number, fourth.text) == (5, HEBREW_BREAD_POST)


def test_xlsx_only_the_first_sheet_is_read():
    workbook = Workbook()
    workbook.active.append(["text"])
    workbook.active.append(["From the first sheet"])
    second_sheet = workbook.create_sheet("More")
    second_sheet.append(["text"])
    second_sheet.append(["From the second sheet"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    report = parse_and_validate(buffer.getvalue(), "two-sheets.xlsx")
    assert [row.text for row in report.valid_rows] == ["From the first sheet"]


def test_xlsx_cell_under_no_column_name_is_ignored():
    report = parse_and_validate(make_xlsx([["text", "likes"], ["Hello", 3, "a stray note"]]), "p.xlsx")
    assert report.issues == []
    assert report.valid_rows[0].metadata == {"likes": "3"}


def test_one_column_csv_keeps_the_commas_in_each_post():
    data = b'text\nHi, friends, the sale starts today\n"Quoted, the way Excel writes it"\n'
    report = parse_and_validate(data, "posts.csv")
    assert [row.text for row in report.valid_rows] == [
        "Hi, friends, the sale starts today",
        "Quoted, the way Excel writes it",
    ]


def test_header_below_a_blank_line_still_decides_the_delimiter():
    report = parse_and_validate(b"\ndate;text\n2025-01-01;Hello, world\n", "posts.csv")
    [row] = report.valid_rows
    assert (row.row_number, row.text, row.metadata) == (3, "Hello, world", {"date": "2025-01-01"})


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
        "extra_cells": 0,
        "duplicate": 1,
        "already_uploaded": 0,
        "inserted": 2,
    }
    duplicate = next(i for i in report.issues if i.code == "duplicate")
    assert duplicate.row_number == 6 and "row 2" in duplicate.message


def test_csv_row_with_more_cells_than_the_header_is_reported_instead_of_cut():
    data = (
        b"text,likes\n"
        b"Closed for the holiday, back on Sunday,2\n"  # the comma splits the text: three cells
        b"Open again,5\n"
        b"Empty cells at the end are fine,7,,\n"
    )
    report = parse_and_validate(data, "posts.csv")
    assert [row.text for row in report.valid_rows] == ["Open again", "Empty cells at the end are fine"]
    [issue] = report.issues
    assert (issue.row_number, issue.code, issue.blocking) == (2, "extra_cells", True)
    assert "quotes" in issue.message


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
        (b"text,likes\nhel\x00lo,1\n", "p.csv", "bad_encoding"),  # the database cannot store a NUL
        ("text\nhello\n".encode("utf-16"), "p.csv", "bad_encoding"),
        (b'text\n"' + b"a" * 140_000, "p.csv", "invalid_csv"),  # a quote that never closes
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


def test_too_many_empty_rows():
    settings = IngestSettings(max_rows=10)  # so at most 2 * 10 + 100 rows are read, empty or not
    few_gaps = b"text\nfirst\n" + b"\n" * 50 + b"last\n"
    assert parse_and_validate(few_gaps, "p.csv", settings).counts["valid"] == 2

    mostly_gaps = b"text\nfirst\n" + b"\n" * 500 + b"last\n"
    with pytest.raises(IngestFileError) as exc_info:
        parse_and_validate(mostly_gaps, "p.csv", settings)
    assert exc_info.value.code == "too_many_empty_rows"


def test_missing_text_column_message_lists_found_columns():
    with pytest.raises(IngestFileError) as exc_info:
        parse_and_validate(b"Post,Date\nhi,1\n", "p.csv")
    assert "post, date" in exc_info.value.message


def test_missing_text_column_message_stays_short_for_a_huge_header():
    header = ",".join(f"column_with_a_long_name_{i}" for i in range(3000))
    with pytest.raises(IngestFileError) as exc_info:
        parse_and_validate(f"{header}\nvalue\n".encode(), "p.csv")
    assert exc_info.value.message.endswith("column_with_a_long_name_9 and 2990 more.")
    assert len(exc_info.value.message) < 400


# ---------------------------------------------------------------- posts the brand already has


def test_posts_the_brand_already_has_are_skipped():
    existing = ["Good post", "  another   GOOD one "]
    data = b"text\nGood post\nAnother good one\nBrand new\n"
    report = parse_and_validate(data, "p.csv", existing_texts=existing)
    assert [r.text for r in report.valid_rows] == ["Brand new"]
    assert [(i.row_number, i.code, i.blocking) for i in report.issues] == [
        (2, "already_uploaded", False),
        (3, "already_uploaded", False),
    ]
    assert report.counts["already_uploaded"] == 2
    assert report.counts["inserted"] == 1


def test_reading_the_file_and_checking_its_rows_can_be_two_steps():
    # The upload route reads the file first, and only then asks the database what the brand has.
    data = b"text,likes\nGood post,1\nBrand new,2\n"
    parsed = parse_file(data, "p.csv")
    assert (parsed.file_format, parsed.header, parsed.text_index) == ("csv", ["text", "likes"], 0)
    assert parsed.rows == [(2, ["Good post", "1"]), (3, ["Brand new", "2"])]

    report = check_rows(parsed, existing_texts=["good post"])
    assert report == parse_and_validate(data, "p.csv", existing_texts=["good post"])
    assert [row.text for row in report.valid_rows] == ["Brand new"]


def test_uploading_the_same_file_twice_adds_nothing():
    data = b"text\nFirst\nSecond\n"
    first = parse_and_validate(data, "p.csv")
    second = parse_and_validate(data, "p.csv", existing_texts=[r.text for r in first.valid_rows])
    assert second.rows_to_insert == []
    assert second.counts["already_uploaded"] == 2
    assert second.rejected is False  # nothing wrong with the file, there is just nothing new in it


# ---------------------------------------------------------------- hostile or damaged Excel files


def rewrite_zip_member(data: bytes, name: str, change) -> bytes:
    """Copy an .xlsx (a zip file), passing the content of one inner file through `change`."""
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as source,
        zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target,
    ):
        for member in source.infolist():
            content = source.read(member.filename)
            target.writestr(member.filename, change(content) if member.filename == name else content)
    return out.getvalue()


SHEET_NAMESPACE = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'


def text_cell(reference: str, text: str) -> str:
    return f'<c r="{reference}" t="inlineStr"><is><t>{text}</t></is></c>'


def xlsx_with_sheet(rows_xml: str, dimension: str = "") -> bytes:
    """A workbook whose only sheet is exactly the XML given here."""
    sheet = f"<worksheet {SHEET_NAMESPACE}>{dimension}<sheetData>{rows_xml}</sheetData></worksheet>"
    return rewrite_zip_member(make_xlsx([["text"]]), "xl/worksheets/sheet1.xml", lambda _: sheet.encode())


def unpacked_size(data: bytes, name: str | None = None) -> int:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        return sum(member.file_size for member in archive.infolist() if name in (None, member.filename))


def assert_too_complex(data: bytes) -> None:
    with pytest.raises(IngestFileError) as exc_info:
        parse_and_validate(data, "hostile.xlsx")
    assert exc_info.value.code == "xlsx_too_complex"


def test_xlsx_that_unpacks_to_more_than_the_limit_is_refused_before_opening(monkeypatch):
    data = make_xlsx([["text"], ["Hi"]])
    monkeypatch.setattr(ingest, "MAX_XLSX_UNPACKED_BYTES", unpacked_size(data) - 1)
    assert_too_complex(data)

    monkeypatch.setattr(ingest, "MAX_XLSX_UNPACKED_BYTES", unpacked_size(data))
    assert parse_and_validate(data, "big.xlsx").counts["valid"] == 1


def test_xlsx_with_oversized_styles_is_refused_before_opening(monkeypatch):
    # openpyxl turns xl/styles.xml into objects about a hundred times its size.
    data = make_xlsx([["text"], ["Hi"]])
    monkeypatch.setattr(ingest, "MAX_XLSX_PART_BYTES", unpacked_size(data, "xl/styles.xml") - 1)
    assert_too_complex(data)

    monkeypatch.setattr(ingest, "MAX_XLSX_PART_BYTES", unpacked_size(data, "xl/styles.xml"))
    assert parse_and_validate(data, "styled.xlsx").counts["valid"] == 1


def test_xlsx_that_lists_the_same_sheet_hundreds_of_times_is_refused():
    # openpyxl goes through the sheet once for every entry, so the same bytes are read over and over.
    def repeat_the_sheet(workbook_xml: bytes) -> bytes:
        entry = re.search(rb"<sheet [^>]*>", workbook_xml).group()
        copies = b"".join(entry.replace(b'name="', b'name="copy %d of ' % i) for i in range(500))
        return workbook_xml.replace(entry, entry + copies)

    assert_too_complex(rewrite_zip_member(make_xlsx([["text"], ["Hi"]]), "xl/workbook.xml", repeat_the_sheet))


def test_xlsx_with_a_cell_millions_of_rows_down_is_refused():
    # A few kilobytes. Without a row limit openpyxl hands back every empty row on the way down.
    rows = f'<row r="1">{text_cell("A1", "text")}</row><row r="3000000">{text_cell("A3000000", "Hi")}</row>'
    with pytest.raises(IngestFileError) as exc_info:
        parse_and_validate(xlsx_with_sheet(rows), "far.xlsx")
    assert exc_info.value.code == "too_many_empty_rows"


def test_xlsx_columns_past_the_column_limit_are_not_read(monkeypatch):
    monkeypatch.setattr(ingest, "MAX_XLSX_COLUMNS", 2)
    report = parse_and_validate(
        make_xlsx([["text", "likes", "notes"], ["Hello", 3, "not read"]]), "wide.xlsx"
    )
    assert report.valid_rows[0].metadata == {"likes": "3"}


def test_xlsx_that_states_a_wrong_size_for_its_sheet_is_read_in_full():
    # Some export tools write "this sheet is one cell" (A1) and then all the rows anyway.
    rows = (
        f'<row r="1">{text_cell("A1", "likes")}{text_cell("B1", "text")}</row>'
        f'<row r="2">{text_cell("A2", "4")}{text_cell("B2", "First post")}</row>'
        f'<row r="3">{text_cell("A3", "9")}{text_cell("B3", "Second post")}</row>'
    )
    report = parse_and_validate(xlsx_with_sheet(rows, '<dimension ref="A1"/>'), "export.xlsx")
    assert [(row.text, row.metadata) for row in report.valid_rows] == [
        ("First post", {"likes": "4"}),
        ("Second post", {"likes": "9"}),
    ]


def test_xlsx_that_needs_a_newer_zip_version_is_a_file_error():
    data = bytearray(make_xlsx([["text"], ["Hi"]]))
    directory_entry = data.find(b"PK\x01\x02")
    data[directory_entry + 6] = 99  # "version needed to extract" 9.9, which Python's zipfile refuses
    with pytest.raises(IngestFileError) as exc_info:
        parse_and_validate(bytes(data), "future.xlsx")
    assert exc_info.value.code == "invalid_xlsx"


def test_xlsx_with_a_sheet_cut_off_in_the_middle_is_a_file_error():
    good = make_xlsx([["text"]] + [[f"Post number {i}"] for i in range(200)])
    damaged = rewrite_zip_member(good, "xl/worksheets/sheet1.xml", lambda xml: xml[: len(xml) // 2])
    with pytest.raises(IngestFileError) as exc_info:
        parse_and_validate(damaged, "damaged.xlsx")
    assert exc_info.value.code == "invalid_xlsx"
