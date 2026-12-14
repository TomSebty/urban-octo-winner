"""Tests for the Brand model, using an in-memory SQLite database."""

import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import Brand, User
from app.schemas.auth import Role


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


def add_user(session, email="dana@example.com") -> User:
    user = User(email=email, hashed_password="not-a-real-hash", role=Role.OWNER)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def test_brand_is_linked_to_its_owner(session):
    owner = add_user(session)
    brand = Brand(name="Cafe Dana", owner_user_id=owner.id)
    session.add(brand)
    session.commit()
    session.refresh(brand)

    assert brand.id is not None
    assert brand.owner.email == "dana@example.com"
    assert [b.name for b in owner.brands] == ["Cafe Dana"]


def test_created_at_is_filled_automatically(session):
    owner = add_user(session)
    brand = Brand(name="Cafe Dana", owner_user_id=owner.id)
    session.add(brand)
    session.commit()
    session.refresh(brand)

    assert brand.created_at is not None


def test_owner_can_have_several_brands(session):
    owner = add_user(session)
    session.add_all(
        [
            Brand(name="Cafe Dana", owner_user_id=owner.id),
            Brand(name="Bakery Dana", owner_user_id=owner.id),
        ]
    )
    session.commit()
    session.refresh(owner)

    assert sorted(b.name for b in owner.brands) == ["Bakery Dana", "Cafe Dana"]


def test_brands_can_be_listed_by_owner(session):
    dana = add_user(session, "dana@example.com")
    noa = add_user(session, "noa@example.com")
    session.add_all(
        [
            Brand(name="Cafe Dana", owner_user_id=dana.id),
            Brand(name="Noa Shoes", owner_user_id=noa.id),
        ]
    )
    session.commit()

    names = session.exec(select(Brand.name).where(Brand.owner_user_id == noa.id)).all()
    assert names == ["Noa Shoes"]


def test_brand_with_unknown_owner_is_rejected(session):
    session.add(Brand(name="Orphan brand", owner_user_id=999))
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        session.commit()


def test_owner_with_brands_cannot_be_deleted(session):
    owner = add_user(session)
    session.add(Brand(name="Cafe Dana", owner_user_id=owner.id))
    session.commit()

    session.delete(owner)
    with pytest.raises(IntegrityError, match="FOREIGN KEY"):
        session.commit()
