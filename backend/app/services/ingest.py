"""Parse and validate an uploaded file of a brand's past posts (CSV or XLSX).

Pure logic: no FastAPI and no database here, so it can be unit-tested on its own.

How the upload endpoint (POST /brands/{id}/ingest/csv) is expected to use it:

    try:
        report = parse_and_validate(await file.read(), file.filename)
    except IngestFileError as exc:
        raise HTTPException(400, detail={"code": exc.code, "message": exc.message})
    for row in report.rows_to_insert:          # inside one DB transaction
        session.add(PastPost(brand_id=brand_id, text=row.text,
                             source_row=row.row_number, metadata=row.metadata))
    return report                              # JSON: counts + issues for the UI
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Iterator
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, computed_field

FileFormat = Literal["csv", "xlsx"]
IssueCode = Literal["empty_text", "too_long", "duplicate"]

TEXT_COLUMN = "text"
CSV_DELIMITERS = (",", ";", "\t")
# utf-8-sig also strips the BOM that Excel adds to "CSV UTF-8".
# cp1255 is what Excel writes for plain "CSV" on a Hebrew Windows machine.
CSV_ENCODINGS = ("utf-8-sig", "cp1255")
XLSX_MAGIC = b"PK\x03\x04"  # .xlsx is a zip file
XLS_MAGIC = b"\xd0\xcf\x11\xe0"  # old binary .xls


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
        for code in ("empty_text", "too_long", "duplicate"):
            counts[code] = sum(1 for issue in self.issues if issue.code == code)
        counts["inserted"] = len(self.rows_to_insert)
        return counts

    @property
    def rows_to_insert(self) -> list[ValidRow]:
        return [] if self.rejected else self.valid_rows


def parse_and_validate(
    data: bytes, filename: str | None, settings: IngestSettings | None = None
) -> IngestReport:
    """Read the file, check every row, and return a report. Raises IngestFileError."""
    settings = settings or IngestSettings()
    if not data:
        raise IngestFileError("empty_file", "The file is empty.")
    if len(data) > settings.max_file_bytes:
        limit_mb = settings.max_file_bytes / (1024 * 1024)
        raise IngestFileError("file_too_large", f"The file is larger than {limit_mb:g} MB.")

    file_format = detect_format(filename, data)
    reader = _read_xlsx if file_format == "xlsx" else _read_csv
    header, header_row, rows = _split_header(reader(data))
    text_index = _text_column_index(header)
    numbered_rows = _numbered_data_rows(rows, header_row + 1, settings.max_rows)
    if not numbered_rows:
        raise IngestFileError("no_rows", "The file has a header but no posts.")

    valid_rows, issues = validate_rows(header, text_index, numbered_rows, settings)
    rejected = settings.reject_on_errors and any(issue.blocking for issue in issues)
    return IngestReport(
        file_format=file_format,
        total_rows=len(numbered_rows),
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
) -> tuple[list[ValidRow], list[RowIssue]]:
    valid_rows: list[ValidRow] = []
    issues: list[RowIssue] = []
    first_seen: dict[str, int] = {}

    for row_number, cells in numbered_rows:
        text = _clean_text(cells[text_index] if text_index < len(cells) else "")
        if not text:
            issues.append(_issue(row_number, "empty_text", "The text cell is empty.", blocking=False))
            continue
        if len(text) > settings.max_post_chars:
            message = f"The post has {len(text)} characters (max {settings.max_post_chars})."
            issues.append(_issue(row_number, "too_long", message, blocking=True))
            continue
        key = " ".join(text.casefold().split())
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


def _read_csv(data: bytes) -> Iterator[list[str]]:
    text = _decode(data)
    first_line = text.split("\n", 1)[0]
    # Pick the delimiter from the header line only: post texts are full of commas and semicolons.
    delimiter = max(CSV_DELIMITERS, key=first_line.count)
    if first_line.count(delimiter) == 0:
        delimiter = ","  # single-column file
    try:
        yield from csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    except csv.Error as exc:
        raise IngestFileError("invalid_csv", f"The CSV file is malformed: {exc}") from exc


def _read_xlsx(data: bytes) -> Iterator[list[str]]:
    from openpyxl import load_workbook  # imported here so CSV-only use doesn't need it

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises several different types for broken files
        raise IngestFileError("invalid_xlsx", "Could not open the Excel file.") from exc
    try:
        sheet = workbook.worksheets[0]  # only the first sheet is read
        for values in sheet.iter_rows(values_only=True):
            yield [_cell_to_str(value) for value in values]
    finally:
        workbook.close()


def _decode(data: bytes) -> str:
    for encoding in CSV_ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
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
        found = ", ".join(column for column in header if column) or "none"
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
