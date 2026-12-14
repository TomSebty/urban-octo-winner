"""Tests for the PastPost model, using an in-memory SQLite database."""

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import Brand, PastPost, User
from app.schemas.auth import Role
from app.services.ingest import parse_and_validate


@pytest.fixture
def session():
    # StaticPool keeps one connection, so the in-memory DB lives for the test.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # SQLite ignores foreign keys unless this is switched on.
    # Postgres always enforces them.
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def brand(session) -> Brand:
    owner = User(
        email="dana@example.com", hashed_password="not-a-real-hash", role=Role.OWNER
    )
    session.add(owner)
    session.commit()
    brand = Brand(name="Cafe Dana", owner_user_id=owner.id)
    session.add(brand)
    session.commit()
    session.refresh(brand)
    return brand


def test_past_post_is_saved_with_its_brand(session, brand):
    post = PastPost(brand_id=brand.id, text="New coffee on the menu!", source_row=2)
    session.add(post)
    session.commit()
    session.refresh(post)

    assert post.id is not None
    assert post.brand.name == "Cafe Dana"
    assert [p.text for p in brand.past_posts] == ["New coffee on the menu!"]
    assert post.created_at is not None


def test_extra_fields_default_to_empty_and_keep_values(session, brand):
    plain = PastPost(brand_id=brand.id, text="Plain post")
    rich = PastPost(
        brand_id=brand.id,
        text="Rich post",
        extra_fields={"date": "2025-03-01", "likes": "134"},
    )
    session.add_all([plain, rich])
    session.commit()
    session.expire_all()

    assert session.get(PastPost, plain.id).extra_fields == {}
    assert session.get(PastPost, rich.id).extra_fields == {
        "date": "2025-03-01",
        "likes": "134",
    }


def test_long_text_is_stored_whole(session, brand):
    long_text = "word " * 2000
    post = PastPost(brand_id=brand.id, text=long_text)
    session.add(post)
    session.commit()
    session.expire_all()

    assert session.get(PastPost, post.id).text == long_text


def test_past_post_with_unknown_brand_is_rejected(session):
    session.add(PastPost(brand_id=999, text="Orphan post"))
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        session.commit()


def test_deleting_a_brand_deletes_its_past_posts(session, brand):
    session.add_all(
        [
            PastPost(brand_id=brand.id, text="One"),
            PastPost(brand_id=brand.id, text="Two"),
        ]
    )
    session.commit()

    session.delete(brand)
    session.commit()

    assert session.exec(select(PastPost)).all() == []


def test_deleting_a_brand_works_after_its_past_posts_were_loaded(session, brand):
    session.add_all(
        [
            PastPost(brand_id=brand.id, text="One"),
            PastPost(brand_id=brand.id, text="Two"),
        ]
    )
    session.commit()
    assert len(brand.past_posts) == 2  # loads the posts into the session

    session.delete(brand)
    session.commit()

    assert session.exec(select(PastPost)).all() == []


def test_removing_a_post_from_its_brand_deletes_it(session, brand):
    session.add_all(
        [
            PastPost(brand_id=brand.id, text="Keep"),
            PastPost(brand_id=brand.id, text="Drop"),
        ]
    )
    session.commit()

    brand.past_posts.remove(next(p for p in brand.past_posts if p.text == "Drop"))
    session.commit()

    assert session.exec(select(PastPost.text)).all() == ["Keep"]


def test_rows_from_an_uploaded_file_can_be_saved(session, brand):
    report = parse_and_validate(
        b"text,likes\nFirst post,12\n,3\nSecond post,\n", "posts.csv"
    )
    session.add_all(
        PastPost(
            brand_id=brand.id,
            text=row.text,
            source_row=row.row_number,
            extra_fields=row.metadata,
        )
        for row in report.rows_to_insert
    )
    session.commit()

    saved = session.exec(select(PastPost).order_by(PastPost.source_row)).all()
    assert [(p.source_row, p.text, p.extra_fields) for p in saved] == [
        (2, "First post", {"likes": "12"}),
        (4, "Second post", {}),
    ]
