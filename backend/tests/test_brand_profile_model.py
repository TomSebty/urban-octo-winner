"""Tests for the brand profile fields (#35) and BannedWord (#36), using in-memory SQLite."""

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import BannedWord, Brand, User
from app.schemas.auth import Role


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # SQLite ignores foreign keys (and ON DELETE CASCADE) unless this is on.
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def brand(session) -> Brand:
    owner = User(email="dana@example.com", hashed_password="x", role=Role.OWNER)
    session.add(owner)
    session.commit()
    brand = Brand(name="Cafe Dana", owner_user_id=owner.id)
    session.add(brand)
    session.commit()
    session.refresh(brand)
    return brand


def test_profile_starts_empty_and_can_be_updated(session, brand):
    assert (brand.business_type, brand.tone, brand.audience) == (None, None, None)

    brand.business_type = "Bakery"
    brand.tone = "Warm and playful"
    brand.audience = "Young families in Tel Aviv"
    session.commit()
    session.expire_all()

    saved = session.get(Brand, brand.id)
    assert saved.tone == "Warm and playful"
    assert saved.audience == "Young families in Tel Aviv"


def test_banned_words_belong_to_their_brand(session, brand):
    session.add_all([BannedWord(brand_id=brand.id, word="cheap"), BannedWord(brand_id=brand.id, word="זול")])
    session.commit()
    session.refresh(brand)

    assert sorted(w.word for w in brand.banned_words) == ["cheap", "זול"]


def test_duplicate_word_for_same_brand_is_rejected(session, brand):
    session.add(BannedWord(brand_id=brand.id, word="cheap"))
    session.commit()

    session.add(BannedWord(brand_id=brand.id, word="cheap"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_same_word_is_allowed_for_another_brand(session, brand):
    other = Brand(name="Other", owner_user_id=brand.owner_user_id)
    session.add(other)
    session.commit()

    session.add_all([BannedWord(brand_id=brand.id, word="cheap"), BannedWord(brand_id=other.id, word="cheap")])
    session.commit()


def test_deleting_brand_deletes_its_banned_words(session, brand):
    session.add(BannedWord(brand_id=brand.id, word="cheap"))
    session.commit()

    session.delete(brand)
    session.commit()

    assert session.exec(select(BannedWord)).all() == []
