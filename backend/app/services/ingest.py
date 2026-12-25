"""Parse and validate an uploaded file of a brand's past posts (CSV or XLSX).

Pure logic: no FastAPI and no database here, so it can be unit-tested on its own.

Used by the upload endpoint, POST /brands/{id}/ingest/csv (app/routes/ingest.py), in two steps.
Reading the file is the slow one, and it needs nothing from the database:

    parsed = parse_file(data, filename)                     # raises IngestFileError
    report = check_rows(parsed, existing_texts=texts_the_brand_already_has)
    for row in report.rows_to_insert: ...                   # saved as PastPost rows, in one transaction

parse_and_validate() does both steps in one call.
A file-level problem raises IngestFileError; row-level problems are listed in report.issues.
"""

from __future__ import annotations

import csv
import io
import zipfile
from collections.abc import Iterable, Iterator, Set
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, get_args

from pydantic import BaseModel, Field, computed_field

FileFormat = Literal["csv", "xlsx"]
IssueCode = Literal["empty_text", "too_long", "extra_cells", "duplicate", "already_uploaded"]

TEXT_COLUMN = "text"
CSV_DELIMITERS = (",", ";", "\t")
# For a file with one column: a character nobody types in a post, so no line is ever split
# and the commas in it stay part of the text.
NO_DELIMITER = "\x1f"
# utf-8-sig also strips the BOM that Excel adds to "CSV UTF-8".
# cp1255 is what Excel writes for plain "CSV" on a Hebrew Windows machine.
CSV_ENCODINGS = ("utf-8-sig", "cp1255")
XLSX_MAGIC = b"PK\x03\x04"  # .xlsx is a zip file
XLS_MAGIC = b"\xd0\xcf\x11\xe0"  # old binary .xls
# An .xlsx is a zip archive of XML files. A small upload can unpack to gigabytes (a "zip bomb"),
# so anything that unpacks to more than this is refused before it is opened. A real workbook
# this large holds about as much text as the largest CSV.
MAX_XLSX_UNPACKED_BYTES = 8 * 1024 * 1024
# openpyxl loads these files of the archive whole and builds objects about a hundred times their
# size. In a real workbook they are a few kilobytes.
XLSX_PARTS_LOADED_WHOLE = ("[Content_Types].xml", "xl/workbook.xml", "xl/styles.xml")
MAX_XLSX_PART_BYTES = 256 * 1024
# How many times over the uploaded bytes may be read while the workbook is open. See _MeteredFile.
XLSX_READ_BUDGET = 4
# Only this many columns of a sheet are read. A sheet can claim to be 16,384 columns wide.
MAX_XLSX_COLUMNS = 200
MAX_COLUMN_NAMES_IN_MESSAGE = 10


class IngestSettings(BaseModel):
    max_file_bytes: int = 5 * 1024 * 1024
    max_rows: int = 5000
    max_post_chars: int = 5000
    # True = all-or-nothing: if any row has a blocking issue, insert nothing.
    reject_on_errors: bool = False


class IngestFileError(Exception):
    """The file as a whole can't be used. The endpoint should return HTTP 400."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ValidRow(BaseModel):
    row_number: int = Field(description="Row number as shown in Excel (the header is row 1)")
    text: str
    metadata: dict[str, str] = Field(default_factory=dict, description="All other non-empty columns")


class RowIssue(BaseModel):
    row_number: int
    code: IssueCode
    message: str
    blocking: bool = Field(description="True = the user should fix it; False = row was just skipped")


class IngestReport(BaseModel):
    file_format: FileFormat
    total_rows: int = Field(description="Data rows in the file, not counting fully blank lines")
    valid_rows: list[ValidRow]
    issues: list[RowIssue]
    rejected: bool = Field(description="Strict mode hit a blocking issue, so nothing is inserted")

    @computed_field  # type: ignore[prop-decorator]
    @property
    def counts(self) -> dict[str, int]:
        counts = {"total": self.total_rows, "valid": len(self.valid_rows)}
        for code in get_args(IssueCode):
            counts[code] = sum(1 for issue in self.issues if issue.code == code)
        counts["inserted"] = len(self.rows_to_insert)
        return counts

    @property
    def rows_to_insert(self) -> list[ValidRow]:
        return [] if self.rejected else self.valid_rows


@dataclass(frozen=True)
class ParsedFile:
    """What parse_file() read: the header and the rows that are not empty. No row is checked yet."""

    file_format: FileFormat
    header: list[str]
    text_index: int  # where the "text" column is in the header
    rows: list[tuple[int, list[str]]]  # (row number as shown in Excel, the row's cells)


def file_too_large(max_file_bytes: int) -> IngestFileError:
    limit_mb = max_file_bytes / (1024 * 1024)
    return IngestFileError("file_too_large", f"The file is larger than {limit_mb:g} MB.")


def text_key(text: str) -> str:
    """Two posts with the same key are the same post: letter case and spacing are ignored."""
    return " ".join(text.casefold().split())


def parse_and_validate(
    data: bytes,
    filename: str | None,
    settings: IngestSettings | None = None,
    *,
    existing_texts: Iterable[str] = (),
) -> IngestReport:
    """Read the file, check every row, and return a report. Raises IngestFileError.

    existing_texts: posts the brand already has. Rows with the same text are skipped
    (code "already_uploaded"), so uploading the same file twice adds nothing.
    """
    settings = settings or IngestSettings()
    return check_rows(parse_file(data, filename, settings), settings, existing_texts=existing_texts)


def parse_file(data: bytes, filename: str | None, settings: IngestSettings | None = None) -> ParsedFile:
    """Read the file into rows. Raises IngestFileError when the file as a whole can't be used."""
    settings = settings or IngestSettings()
    if not data:
        raise IngestFileError("empty_file", "The file is empty.")
    if len(data) > settings.max_file_bytes:
        raise file_too_large(settings.max_file_bytes)

    file_format = detect_format(filename, data)
    # Empty rows are skipped and are not counted as posts, but they still have to be read.
    # A file may have as many of them as posts, and then reading stops: a sheet can be millions
    # of rows long with nothing in it.
    max_physical_rows = 2 * settings.max_rows + 100
    if file_format == "xlsx":
        all_rows = _read_xlsx(data, max_physical_rows)
    else:
        all_rows = _read_csv(data)
    header, header_row, rows = _split_header(_stop_after(all_rows, max_physical_rows))
    text_index = _text_column_index(header)
    numbered_rows = _numbered_data_rows(rows, header_row + 1, settings.max_rows)
    if not numbered_rows:
        raise IngestFileError("no_rows", "The file has a header but no posts.")
    return ParsedFile(file_format=file_format, header=header, text_index=text_index, rows=numbered_rows)


def check_rows(
    parsed: ParsedFile, settings: IngestSettings | None = None, *, existing_texts: Iterable[str] = ()
) -> IngestReport:
    """Check every row of a file that parse_file() read, against the posts the brand already has."""
    settings = settings or IngestSettings()
    existing_keys = {text_key(text) for text in existing_texts}
    valid_rows, issues = validate_rows(parsed.header, parsed.text_index, parsed.rows, settings, existing_keys)
    rejected = settings.reject_on_errors and any(issue.blocking for issue in issues)
    return IngestReport(
        file_format=parsed.file_format,
        total_rows=len(parsed.rows),
        valid_rows=valid_rows,
        issues=issues,
        rejected=rejected,
    )


def detect_format(filename: str | None, data: bytes) -> FileFormat:
    name = (filename or "").lower()
    if data.startswith(XLS_MAGIC) or name.endswith(".xls"):
        raise IngestFileError(
            "unsupported_format", "Old .xls files are not supported. Save the file as .xlsx or CSV."
        )
    if data.startswith(XLSX_MAGIC):
        return "xlsx"
    if name.endswith(".xlsx"):
        raise IngestFileError("invalid_xlsx", "The file is named .xlsx but is not a valid Excel file.")
    if name == "" or name.endswith((".csv", ".txt")):
        return "csv"
    raise IngestFileError("unsupported_format", "Upload a CSV or an Excel (.xlsx) file.")


def validate_rows(
    header: list[str],
    text_index: int,
    numbered_rows: list[tuple[int, list[str]]],
    settings: IngestSettings,
    existing_keys: Set[str] = frozenset(),
) -> tuple[list[ValidRow], list[RowIssue]]:
    valid_rows: list[ValidRow] = []
    issues: list[RowIssue] = []
    first_seen: dict[str, int] = {}

    for row_number, cells in numbered_rows:
        if any(cell.strip() for cell in cells[len(header) :]):
            # Only a CSV row can be longer than the header (Excel rows all come with the same
            # number of cells). It is usually a comma inside a text that is not in quotes,
            # and saving the row would save a post that is cut off at that comma.
            message = (
                f"The row has more cells than the header has columns ({len(header)}). "
                "If the text has a comma in it, put the text in quotes."
            )
            issues.append(_issue(row_number, "extra_cells", message, blocking=True))
            continue
        text = _clean_text(cells[text_index] if text_index < len(cells) else "")
        if not text:
            issues.append(_issue(row_number, "empty_text", "The text cell is empty.", blocking=False))
            continue
        if len(text) > settings.max_post_chars:
            message = f"The post has {len(text)} characters (max {settings.max_post_chars})."
            issues.append(_issue(row_number, "too_long", message, blocking=True))
            continue
        key = text_key(text)
        if key in existing_keys:
            message = "This post was already uploaded for the brand."
            issues.append(_issue(row_number, "already_uploaded", message, blocking=False))
            continue
        if key in first_seen:
            message = f"Same text as row {first_seen[key]}."
            issues.append(_issue(row_number, "duplicate", message, blocking=False))
            continue
        first_seen[key] = row_number
        metadata = {
            column: cells[i].strip()
            for i, column in enumerate(header)
            if i != text_index and column and i < len(cells) and cells[i].strip()
        }
        valid_rows.append(ValidRow(row_number=row_number, text=text, metadata=metadata))

    return valid_rows, issues


# ---------------------------------------------------------------- readers


def _stop_after(rows: Iterable[list[str]], max_physical_rows: int) -> Iterator[list[str]]:
    """Pass the rows on, and refuse the file once it turns out to be mostly empty rows.

    A file with too many posts is refused earlier, by _numbered_data_rows. Getting this far
    means that thousands of the rows were empty.
    """
    for count, cells in enumerate(rows, start=1):
        if count > max_physical_rows:
            raise IngestFileError(
                "too_many_empty_rows",
                "The file has thousands of empty rows. Delete them, or copy the posts into a new file.",
            )
        yield cells


def _read_csv(data: bytes) -> Iterator[list[str]]:
    text = _decode(data)
    # The header is the first line that is not blank. The delimiter is picked from it only:
    # post texts are full of commas and semicolons.
    header_line = next((line for line in io.StringIO(text, newline=None) if line.strip()), "")
    delimiter = max(CSV_DELIMITERS, key=header_line.count)
    if header_line.count(delimiter) == 0:
        delimiter = NO_DELIMITER  # one column: every line is one post, commas and all
    try:
        yield from csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    except csv.Error as exc:
        raise IngestFileError("invalid_csv", f"The CSV file is malformed: {exc}") from exc


def _read_xlsx(data: bytes, max_physical_rows: int) -> Iterator[list[str]]:
    from openpyxl import load_workbook  # imported here so CSV-only use doesn't need it

    _refuse_heavy_xlsx(data)
    source = _MeteredFile(data, budget=XLSX_READ_BUDGET * len(data))
    try:
        # keep_links=False: other files that the workbook points to are not looked at.
        workbook = load_workbook(source, read_only=True, data_only=True, keep_links=False)
        sheet = workbook.worksheets[0]  # only the first sheet is read
    except IngestFileError:
        raise
    except Exception as exc:  # openpyxl raises several different types for broken files
        raise IngestFileError("invalid_xlsx", "Could not open the Excel file.") from exc
    try:
        # max_row and max_col keep the work bounded. A tiny file can hold one cell in row four
        # billion, or claim 16,384 columns, and openpyxl would fill in every row and cell up to it.
        # They also replace the size that the sheet states about itself, which some export tools
        # get wrong. One row past the limit is asked for, so that _stop_after sees there are more.
        bounded_rows = sheet.iter_rows(
            values_only=True, max_row=max_physical_rows + 1, max_col=MAX_XLSX_COLUMNS
        )
        for values in bounded_rows:
            yield [_cell_to_str(value) for value in values]
    except IngestFileError:
        raise
    except Exception as exc:  # the workbook opened, but the sheet itself is damaged
        raise IngestFileError("invalid_xlsx", "Could not read the Excel sheet.") from exc
    finally:
        workbook.close()


def _too_complex(problem: str) -> IngestFileError:
    advice = "Copy the posts into a new Excel file, or save the sheet as CSV."
    return IngestFileError("xlsx_too_complex", f"{problem} {advice}")


def _refuse_heavy_xlsx(data: bytes) -> None:
    """Check the sizes that the archive declares, before openpyxl unpacks anything."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
    except Exception as exc:  # BadZipFile, and other types for archives zipfile cannot handle
        raise IngestFileError("invalid_xlsx", "Could not open the Excel file.") from exc
    if sum(member.file_size for member in members) > MAX_XLSX_UNPACKED_BYTES:
        limit_mb = MAX_XLSX_UNPACKED_BYTES / (1024 * 1024)
        raise _too_complex(f"The Excel file holds more than {limit_mb:g} MB once it is unpacked.")
    for member in members:
        if member.filename in XLSX_PARTS_LOADED_WHOLE and member.file_size > MAX_XLSX_PART_BYTES:
            raise _too_complex("The Excel file has far more formatting or sheets than a list of posts needs.")


class _MeteredFile(io.BytesIO):
    """The uploaded workbook, with a cap on how many bytes may be read from it in total.

    openpyxl goes through a sheet's file once for every sheet entry that points to it. A small
    workbook that lists the same sheet thousands of times asks for hours of work that way.
    Reading the same bytes over and over is what gives such a file away: a normal workbook is
    read about twice.
    """

    def __init__(self, data: bytes, budget: int) -> None:
        super().__init__(data)
        self._bytes_left = budget

    def read(self, size: int | None = -1) -> bytes:
        chunk = super().read(size)
        self._bytes_left -= len(chunk)
        if self._bytes_left < 0:
            raise _too_complex("The Excel file is built in a way that takes too long to read.")
        return chunk


def _decode(data: bytes) -> str:
    for encoding in CSV_ENCODINGS:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        # NUL characters mean a UTF-16 or binary file that only looked readable.
        # The database could not store them either.
        if "\x00" not in text:
            return text
        break
    raise IngestFileError("bad_encoding", 'Could not read the text. Save the file as "CSV UTF-8".')


# ---------------------------------------------------------------- helpers


def _split_header(rows: Iterable[list[str]]) -> tuple[list[str], int, Iterator[list[str]]]:
    """Return (header, the row number it sits on, iterator over the rows after it)."""
    iterator = iter(rows)
    for row_number, cells in enumerate(iterator, start=1):
        if any(cell.strip() for cell in cells):  # first non-blank line is the header
            return [cell.strip().lower() for cell in cells], row_number, iterator
    raise IngestFileError("empty_file", "The file has no content.")


def _text_column_index(header: list[str]) -> int:
    if TEXT_COLUMN not in header:
        # Only the first names, cut short: the header of a wrong file can be megabytes long.
        names = [column[:40] for column in header if column]
        found = ", ".join(names[:MAX_COLUMN_NAMES_IN_MESSAGE]) or "none"
        if len(names) > MAX_COLUMN_NAMES_IN_MESSAGE:
            found += f" and {len(names) - MAX_COLUMN_NAMES_IN_MESSAGE} more"
        raise IngestFileError(
            "missing_text_column",
            f'The file needs a column named "{TEXT_COLUMN}". Columns found: {found}.',
        )
    return header.index(TEXT_COLUMN)


def _numbered_data_rows(
    rows: Iterator[list[str]], first_row: int, max_rows: int
) -> list[tuple[int, list[str]]]:
    numbered: list[tuple[int, list[str]]] = []
    for row_number, cells in enumerate(rows, start=first_row):
        if not any(cell.strip() for cell in cells):
            continue  # fully blank line, e.g. trailing rows Excel leaves behind
        numbered.append((row_number, cells))
        if len(numbered) > max_rows:
            raise IngestFileError("too_many_rows", f"The file has more than {max_rows} posts.")
    return numbered


def _clean_text(value: str) -> str:
    return value.replace("\r\n", "\n").replace("\r", "\n").strip()


def _cell_to_str(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value)


def _issue(row_number: int, code: IssueCode, message: str, *, blocking: bool) -> RowIssue:
    return RowIssue(row_number=row_number, code=code, message=message, blocking=blocking)
