# Past posts upload

BrandVoice learns a brand's voice from posts the brand already published. The brand owner
uploads them as a CSV or Excel file, on the brand profile screen or through the API.

## The file

- CSV (`.csv`) or Excel (`.xlsx`, first sheet only). Old `.xls` files are not supported.
- The first row is the header. One column must be named `text` (any letter case). It holds the post.
- Every other column (date, likes, link, ...) is kept with the post as extra fields.
- CSV files can be UTF-8 (with or without a BOM) or Windows-1255, which is what Excel writes
  for plain "CSV" on a Hebrew Windows machine. Comma, semicolon and tab separators are detected.
- In a CSV with more than one column, a text that has a comma in it must be in quotes. Excel
  does that by itself. A file with only the `text` column needs no quotes: every line is one post.

Example:

| text                                   | date       | likes |
| -------------------------------------- | ---------- | ----- |
| Fresh challah every Friday from 7:00   | 2025-03-01 | 134   |
| Closed for the holiday, back on Sunday | 2025-03-08 | 12    |

Limits: 5 MB per file, 5000 posts per file, 5000 characters per post. Empty rows are skipped,
but a file that is mostly empty rows is refused. For Excel files see also "Excel files that are
built to overload the server" below.

To try it out, upload `backend/tests/data/sample_past_posts.xlsx` (six posts, two of them in Hebrew).

## What is saved and what is skipped

Each valid row becomes one row in `past_posts`: `text`, `source_row` (the row number as Excel
shows it) and `extra_fields` (the other columns). A row is skipped, and listed in the response, when:

| code               | meaning                                                       | blocking |
| ------------------ | ------------------------------------------------------------- | -------- |
| `empty_text`       | the text cell is empty                                        | no       |
| `too_long`         | the post is longer than 5000 characters                       | yes      |
| `extra_cells`      | CSV only: the row has more cells than the header has columns, | yes      |
|                    | usually because of a comma in a text that is not in quotes    |          |
| `duplicate`        | same text as an earlier row in the file                       | no       |
| `already_uploaded` | the brand already has this post                               | no       |

Texts are compared ignoring letter case and spacing, so uploading the same file twice adds
nothing. A file is saved in one transaction: all of its valid rows, or none. Uploads for the
same brand are handled one at a time, so two uploads sent at the same moment cannot save a
post twice.

## API

`POST /brands/{brand_id}/ingest/csv` takes a multipart form with one field, `file`.
Brand owner (or admin) only.

```bash
curl -X POST http://localhost:8000/brands/1/ingest/csv \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@posts.xlsx"
```

Response `200`:

```json
{
  "file_format": "xlsx",
  "total_rows": 5,
  "inserted": 3,
  "skipped": { "empty_text": 1, "too_long": 0, "extra_cells": 0, "duplicate": 1, "already_uploaded": 0 },
  "issues": [
    { "row_number": 3, "code": "empty_text", "message": "The text cell is empty.", "blocking": false },
    { "row_number": 5, "code": "duplicate", "message": "Same text as row 2.", "blocking": false }
  ],
  "issues_truncated": false,
  "rejected": false
}
```

- `issues` lists at most 200 skipped rows, and `issues_truncated` says when there are more.
  Rows that are `already_uploaded` come last, so they cannot push a real problem out of the
  list. `skipped` always counts the whole file.
- Add `?strict=true` to save nothing when any row has a blocking issue. The response then has
  `"rejected": true` and `"inserted": 0`.

Errors:

| status | `detail`                                  | when                                        |
| ------ | ----------------------------------------- | ------------------------------------------- |
| 400    | `{ "code": "...", "message": "..." }`     | the file can't be used, see the codes below |
| 413    | `{ "code": "file_too_large", "message" }` | the file is over 5 MB                       |
| 401    | text                                      | no token, or an invalid one                 |
| 403    | text                                      | not the brand's owner                       |
| 404    | text                                      | no such brand                               |
| 422    | list                                      | the `file` field is missing                 |

Codes for 400: `empty_file`, `unsupported_format`, `invalid_csv`, `invalid_xlsx`, `bad_encoding`,
`missing_text_column`, `no_rows`, `too_many_rows`, `too_many_empty_rows`, `xlsx_too_complex`.
A request that is not a form upload at all gets FastAPI's own 400, where `detail` is a text.

A request that is clearly too large is cut off while it arrives and answered with 413, before
the login check, so the server never stores an oversized upload.

## Excel files that are built to overload the server

An `.xlsx` is a zip archive of XML files, and openpyxl, which reads it, trusts what the file says
about itself. A file of a few kilobytes can claim a cell in row four billion, or list one sheet
thousands of times, and keep the server busy for hours. These limits stop that. A file that
breaks one of them gets `xlsx_too_complex`, or `too_many_empty_rows` for the first one:

- Rows are read up to twice the post limit (empty rows included), and only the first 200 columns.
- The archive may unpack to 8 MB at most. That holds about as much text as the largest CSV.
- `xl/styles.xml`, `xl/workbook.xml` and `[Content_Types].xml` may be 256 KB each. openpyxl
  loads them whole. In a normal workbook they are a few kilobytes.
- The uploaded bytes may be read four times over in total. A normal workbook is read about twice.

The server also reads one upload at a time, and holds no database connection while it reads.
Heavy files then wait in line, and the rest of the API stays quick.

With these, the worst files we could build take about three seconds and 80 MB of extra memory. That
was measured with files built for the purpose, not proven: openpyxl is not made for hostile
input, so if the upload is ever opened to the public, read the file in a separate process with
a time and memory limit.

## Where the code is

- `app/services/ingest.py`: reads the file and checks every row. No FastAPI and no database,
  so it is unit-tested on its own (`tests/test_ingest.py`).
- `app/routes/ingest.py`: the route. Checks who is asking, saves the rows, builds the response
  (`tests/test_ingest_api.py`).
- `frontend/src/components/past-posts-upload.tsx`: the upload section on the brand profile screen.
