"""Tests for the past-posts upload route (#44, #45), with an in-memory SQLite DB."""

import io
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import event
from sqlalchemy.dialects import postgresql
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.security import create_access_token
from app.db import get_session
from app.main import app
from app.models import Brand, PastPost, User, UserBrandMembership
from app.routes import ingest as ingest_routes
from app.routes.ingest import MAX_ISSUES_RETURNED, MAX_REQUEST_BYTES
from app.schemas.auth import Role
from app.services import ingest as ingest_service

SECRET = "test-secret-that-is-at-least-32-bytes-long"
CSV = "text/csv"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
NOTHING_SKIPPED = {"empty_text": 0, "too_long": 0, "extra_cells": 0, "duplicate": 0, "already_uploaded": 0}
# Six posts, saved by a spreadsheet program (LibreOffice). See tests/test_ingest.py.
SAMPLE_XLSX = Path(__file__).parent / "data" / "sample_past_posts.xlsx"

# Hebrew sample post ("Fresh challah for Shabbat"), written as escapes so the source file stays English-only.
HEBREW_POST = "\u05d7\u05dc\u05d5\u05ea \u05d8\u05e8\u05d9\u05d5\u05ea \u05dc\u05e9\u05d1\u05ea"


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)


@pytest.fixture(autouse=True)
def embed_calls(monkeypatch):
    """Replaces the after-upload embedding (Gemini) with a recorder."""
    calls = []
    monkeypatch.setattr(ingest_routes, "embed_after_upload", lambda bind, brand_id: calls.append(brand_id))
    return calls


@pytest.fixture
def session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(session):
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_user(session, email: str, role: Role) -> User:
    user = User(email=email, hashed_password="x", role=role)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


@pytest.fixture
def owner(session):
    return make_user(session, "owner@example.com", Role.OWNER)


@pytest.fixture
def brand(session, owner):
    brand = Brand(name="Cafe Dana", owner_user_id=owner.id)
    session.add(brand)
    session.commit()
    session.refresh(brand)
    return brand


def make_xlsx(rows: list[list[object]]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def upload(client, brand, user, data: bytes, filename="posts.csv", content_type=CSV, **params):
    return client.post(
        f"/brands/{brand.id}/ingest/csv",
        files={"file": (filename, data, content_type)},
        params=params,
        headers=auth(user),
    )


def saved_posts(session, brand) -> list[PastPost]:
    return session.exec(select(PastPost).where(PastPost.brand_id == brand.id).order_by(PastPost.id)).all()


@contextmanager
def sql_sent(session):
    """The statements sent to the database inside the block, written the way PostgreSQL gets them.

    SQLite, which these tests run on, has no row locks and leaves FOR UPDATE out of its own SQL.
    """
    sent: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        if context.compiled is not None:
            sent.append(str(context.compiled.statement.compile(dialect=postgresql.dialect())))

    event.listen(session.get_bind(), "before_cursor_execute", record)
    try:
        yield sent
    finally:
        event.remove(session.get_bind(), "before_cursor_execute", record)


# ---------------------------------------------------------------- saving rows


def test_owner_uploads_csv_and_rows_are_saved(client, session, owner, brand):
    data = b"text,date,likes\nFresh bread at 7,2025-03-01,12\nSecond post,,\n"
    response = upload(client, brand, owner, data)
    assert response.status_code == 200
    assert response.json() == {
        "file_format": "csv",
        "total_rows": 2,
        "inserted": 2,
        "skipped": NOTHING_SKIPPED,
        "issues": [],
        "issues_truncated": False,
        "rejected": False,
    }
    assert [(p.source_row, p.text, p.extra_fields) for p in saved_posts(session, brand)] == [
        (2, "Fresh bread at 7", {"date": "2025-03-01", "likes": "12"}),
        (3, "Second post", {}),
    ]


def test_upload_schedules_embedding_only_when_rows_were_saved(client, owner, brand, embed_calls):
    upload(client, brand, owner, b"text\nFresh bread at 7\n")
    assert embed_calls == [brand.id]
    upload(client, brand, owner, b"text\nFresh bread at 7\n")  # same file again: nothing new
    assert embed_calls == [brand.id]


def test_sample_xlsx_ingests(client, session, owner, brand):
    response = upload(client, brand, owner, SAMPLE_XLSX.read_bytes(), SAMPLE_XLSX.name, XLSX)
    assert response.status_code == 200
    assert response.json() == {
        "file_format": "xlsx",
        "total_rows": 6,
        "inserted": 6,
        "skipped": NOTHING_SKIPPED,
        "issues": [],
        "issues_truncated": False,
        "rejected": False,
    }
    posts = saved_posts(session, brand)
    assert len(posts) == 6
    assert posts[2].text == "We are closed on Friday for a family event, back on Sunday."
    assert posts[2].extra_fields == {"date": "2025-03-07T00:00:00", "likes": "41", "platform": "facebook"}


def test_xlsx_with_hebrew_text_a_number_and_an_empty_cell(client, session, owner, brand):
    data = make_xlsx([["text", "likes"], [HEBREW_POST, 40], ["Second post", None]])
    response = upload(client, brand, owner, data, "posts.xlsx", XLSX)
    assert response.status_code == 200
    assert response.json()["inserted"] == 2
    assert [(p.text, p.extra_fields) for p in saved_posts(session, brand)] == [
        (HEBREW_POST, {"likes": "40"}),
        ("Second post", {}),
    ]


def test_hebrew_csv_saved_by_excel_is_read_correctly(client, session, owner, brand):
    data = f"text\n{HEBREW_POST}\n".encode("cp1255")  # what Excel writes for "CSV" on Hebrew Windows
    assert upload(client, brand, owner, data).json()["inserted"] == 1
    assert saved_posts(session, brand)[0].text == HEBREW_POST


def test_mixed_file_saves_valid_rows_and_reports_the_rest(client, session, owner, brand):
    too_long = "x" * 5001
    data = f"text,likes\nGood post,1\n,5\n{too_long},2\ngood   POST,3\nAnother good one,4\n".encode()
    response = upload(client, brand, owner, data)
    body = response.json()
    assert response.status_code == 200
    assert (body["total_rows"], body["inserted"]) == (5, 2)
    assert body["skipped"] == {**NOTHING_SKIPPED, "empty_text": 1, "too_long": 1, "duplicate": 1}
    assert [(i["row_number"], i["code"], i["blocking"]) for i in body["issues"]] == [
        (3, "empty_text", False),
        (4, "too_long", True),
        (5, "duplicate", False),
    ]
    assert [p.text for p in saved_posts(session, brand)] == ["Good post", "Another good one"]


def test_row_split_by_a_comma_is_reported_and_not_saved_cut(client, session, owner, brand):
    data = b"text,likes\nClosed for the holiday, back on Sunday,2\nOpen again,5\n"
    body = upload(client, brand, owner, data).json()
    assert (body["inserted"], body["skipped"]) == (1, {**NOTHING_SKIPPED, "extra_cells": 1})
    [issue] = body["issues"]
    assert (issue["row_number"], issue["code"], issue["blocking"]) == (2, "extra_cells", True)
    assert [p.text for p in saved_posts(session, brand)] == ["Open again"]


def test_long_issue_lists_are_cut_but_counts_cover_the_whole_file(client, owner, brand):
    rows_without_text = "".join(f",{i}\n" for i in range(MAX_ISSUES_RETURNED + 50))
    body = upload(client, brand, owner, f"text,likes\nReal post,1\n{rows_without_text}".encode()).json()
    assert body["inserted"] == 1
    assert body["skipped"]["empty_text"] == MAX_ISSUES_RETURNED + 50
    assert len(body["issues"]) == MAX_ISSUES_RETURNED
    assert body["issues_truncated"] is True


def test_problem_rows_are_listed_before_rows_the_brand_already_has(client, owner, brand):
    old_posts = "".join(f"Old post {i}\n" for i in range(MAX_ISSUES_RETURNED + 50))
    upload(client, brand, owner, f"text\n{old_posts}".encode())

    # The same export a month later: every old row again, then a row with no text and one new post.
    body = upload(client, brand, owner, f"text,likes\n{old_posts},7\nNew post,1\n".encode()).json()
    assert body["inserted"] == 1
    assert body["skipped"] == {
        **NOTHING_SKIPPED,
        "empty_text": 1,
        "already_uploaded": MAX_ISSUES_RETURNED + 50,
    }
    assert body["issues_truncated"] is True
    first, second = body["issues"][:2]
    assert (first["row_number"], first["code"]) == (MAX_ISSUES_RETURNED + 52, "empty_text")  # not cut off
    assert (second["row_number"], second["code"]) == (2, "already_uploaded")  # then the rest, in row order


# ---------------------------------------------------------------- uploading again


def test_upload_locks_the_brand_row_before_it_reads_the_posts_the_brand_has(client, session, owner, brand):
    # Two uploads for one brand must not both miss each other's rows and save the same posts twice.
    # PostgreSQL makes the second one wait on the brand's row lock.
    with sql_sent(session) as sent:
        upload(client, brand, owner, b"text\nHello\n")

    lock = next(i for i, sql in enumerate(sent) if "FOR NO KEY UPDATE" in sql)
    first_read_of_posts = next(i for i, sql in enumerate(sent) if "FROM past_posts" in sql)
    assert "FROM brands" in sent[lock]
    assert lock < first_read_of_posts


def test_file_is_read_with_no_transaction_open_and_a_refused_file_never_locks_the_brand(
    client, session, owner, brand, monkeypatch
):
    # Reading a big file takes a second or two. Nobody should wait on the database for that,
    # and only one upload reads at a time, so the rest of the API stays quick.
    real_parse_file = ingest_routes.parse_file
    in_transaction_while_reading = []
    one_at_a_time_while_reading = []

    def watched_parse_file(*args, **kwargs):
        in_transaction_while_reading.append(session.in_transaction())
        one_at_a_time_while_reading.append(ingest_routes._one_file_at_a_time.locked())
        return real_parse_file(*args, **kwargs)

    monkeypatch.setattr(ingest_routes, "parse_file", watched_parse_file)

    with sql_sent(session) as sent:
        response = upload(client, brand, owner, b"title\nNo text column\n")

    assert response.status_code == 400
    assert in_transaction_while_reading == [False]
    assert one_at_a_time_while_reading == [True]
    assert not ingest_routes._one_file_at_a_time.locked()  # given back, also when the file is refused
    assert not any("FOR NO KEY UPDATE" in sql or "FROM past_posts" in sql for sql in sent)


def test_brand_deleted_while_the_file_was_being_read_is_404(client, session, owner, brand, monkeypatch):
    real_parse_file = ingest_routes.parse_file

    def parse_file_while_the_brand_is_deleted(*args, **kwargs):
        session.delete(session.get(Brand, brand.id))
        session.commit()
        return real_parse_file(*args, **kwargs)

    monkeypatch.setattr(ingest_routes, "parse_file", parse_file_while_the_brand_is_deleted)

    response = upload(client, brand, owner, b"text\nHello\n")

    assert (response.status_code, response.json()["detail"]) == (404, "Brand not found.")
    assert session.exec(select(PastPost)).all() == []


def test_uploading_again_saves_only_the_new_posts(client, session, owner, brand):
    assert upload(client, brand, owner, b"text\nFirst post\nSecond post\n").json()["inserted"] == 2

    body = upload(client, brand, owner, b"text\nfirst  POST\nSecond post\nThird post\n").json()
    assert body["inserted"] == 1
    assert body["skipped"] == {**NOTHING_SKIPPED, "already_uploaded": 2}
    assert [p.text for p in saved_posts(session, brand)] == ["First post", "Second post", "Third post"]


def test_another_brand_can_upload_the_same_post(client, session, owner, brand):
    other = Brand(name="Other brand", owner_user_id=owner.id)
    session.add(other)
    session.commit()
    session.refresh(other)

    assert upload(client, brand, owner, b"text\nShared post\n").json()["inserted"] == 1
    assert upload(client, other, owner, b"text\nShared post\n").json()["inserted"] == 1


# ---------------------------------------------------------------- strict mode


def test_strict_saves_nothing_when_a_row_is_blocking(client, session, owner, brand):
    data = f"text\nGood post\n{'x' * 5001}\n".encode()

    body = upload(client, brand, owner, data, strict="true").json()
    assert (body["rejected"], body["inserted"]) == (True, 0)
    assert saved_posts(session, brand) == []

    body = upload(client, brand, owner, data).json()  # the default keeps the good rows
    assert (body["rejected"], body["inserted"]) == (False, 1)
    assert [p.text for p in saved_posts(session, brand)] == ["Good post"]


def test_strict_still_saves_when_rows_were_only_skipped(client, owner, brand):
    body = upload(client, brand, owner, b"text,likes\nGood post,1\n,2\nGood post,3\n", strict="true").json()
    assert (body["rejected"], body["inserted"]) == (False, 1)


# ---------------------------------------------------------------- files that can't be used


@pytest.mark.parametrize(
    ("data", "filename", "code"),
    [
        (b"title,date\nHello,2025\n", "posts.csv", "missing_text_column"),
        (b"", "posts.csv", "empty_file"),
        (b"text\n", "posts.csv", "no_rows"),
        (b"text\nhi\n", "posts.pdf", "unsupported_format"),
        (b"not really excel", "posts.xlsx", "invalid_xlsx"),
        (b"\xd0\xcf\x11\xe0 old excel", "posts.xls", "unsupported_format"),
        (b"text,likes\nhel\x00lo,1\n", "posts.csv", "bad_encoding"),  # PostgreSQL cannot store a NUL
        (b"text\nfirst\n" + b"\n" * 11_000 + b"last\n", "posts.csv", "too_many_empty_rows"),
    ],
)
def test_invalid_file_returns_400_with_details_and_saves_nothing(
    client, session, owner, brand, data, filename, code
):
    response = upload(client, brand, owner, data, filename)
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert detail["code"] == code
    assert detail["message"]
    assert saved_posts(session, brand) == []


def test_missing_text_column_says_which_columns_were_found(client, owner, brand):
    detail = upload(client, brand, owner, b"Post,Date\nhi,1\n").json()["detail"]
    assert detail == {
        "code": "missing_text_column",
        "message": 'The file needs a column named "text". Columns found: post, date.',
    }


def test_excel_file_built_to_overload_the_server_returns_400(client, session, owner, brand, monkeypatch):
    # The real limits are megabytes; here the limit is lowered instead of building a huge file.
    monkeypatch.setattr(ingest_service, "MAX_XLSX_UNPACKED_BYTES", 1000)
    response = upload(client, brand, owner, make_xlsx([["text"], ["Hi"]]), "posts.xlsx", XLSX)
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "xlsx_too_complex"
    assert saved_posts(session, brand) == []


def test_file_over_the_size_limit_returns_413_and_saves_nothing(client, session, owner, brand):
    data = b"text\n" + b"a" * (5 * 1024 * 1024)  # 5 bytes over the 5 MB limit
    response = upload(client, brand, owner, data)
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "file_too_large"
    assert saved_posts(session, brand) == []


def test_oversized_request_is_refused_while_it_arrives_even_without_a_login(client, session, owner, brand):
    huge = b"text\n" + b"a" * (MAX_REQUEST_BYTES + 1)
    files = {"file": ("posts.csv", huge, CSV)}

    # 413, not 401: the body is cut off before the route (and its login check) would read all of it.
    response = client.post(f"/brands/{brand.id}/ingest/csv", files=files)
    assert response.status_code == 413
    assert response.json()["detail"]["code"] == "file_too_large"

    assert upload(client, brand, owner, huge).status_code == 413
    assert saved_posts(session, brand) == []


def test_request_without_a_file_is_422(client, owner, brand):
    response = client.post(f"/brands/{brand.id}/ingest/csv", headers=auth(owner))
    assert response.status_code == 422


# ---------------------------------------------------------------- who may upload


def test_only_the_owner_or_an_admin_can_upload(client, session, owner, brand):
    creator = make_user(session, "creator@example.com", Role.CREATOR)
    session.add(UserBrandMembership(user_id=creator.id, brand_id=brand.id))
    session.commit()
    stranger = make_user(session, "stranger@example.com", Role.OWNER)
    admin = make_user(session, "admin@example.com", Role.ADMIN)
    data = b"text\nA post\n"

    assert upload(client, brand, creator, data).status_code == 403  # on the brand, but not its owner
    assert upload(client, brand, stranger, data).status_code == 403
    assert saved_posts(session, brand) == []

    assert upload(client, brand, admin, data).status_code == 200
    assert len(saved_posts(session, brand)) == 1


def test_unknown_brand_is_404_and_no_token_is_401(client, owner, brand):
    files = {"file": ("posts.csv", b"text\nA post\n", CSV)}
    assert client.post("/brands/9999/ingest/csv", files=files, headers=auth(owner)).status_code == 404
    assert client.post(f"/brands/{brand.id}/ingest/csv", files=files).status_code == 401


def test_swagger_shows_a_file_field_for_the_upload(client):
    operation = client.get("/openapi.json").json()["paths"]["/brands/{brand_id}/ingest/csv"]["post"]
    assert "multipart/form-data" in operation["requestBody"]["content"]
    assert {"400", "413"} <= set(operation["responses"])
