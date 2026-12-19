"""Tests for the ApprovalDecision model (#85), using an in-memory SQLite database."""

import pytest
from sqlalchemy import event
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import ApprovalDecision, Brand, ContentPost, Decision, User
from app.schemas.auth import Role


@pytest.fixture
def session():
    # StaticPool keeps one connection, so the in-memory DB lives for the test.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    # SQLite ignores foreign keys (and so CASCADE / SET NULL) unless this is on.
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _record):
        dbapi_connection.execute("PRAGMA foreign_keys=ON")

    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def owner(session) -> User:
    user = User(email="dana@example.com", hashed_password="not-a-real-hash", role=Role.OWNER)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


@pytest.fixture
def post(session, owner) -> ContentPost:
    brand = Brand(name="Cafe Dana", owner_user_id=owner.id)
    session.add(brand)
    session.commit()
    post = ContentPost(brand_id=brand.id, title="New coffee")
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


def _history(session, post_id: int) -> list[ApprovalDecision]:
    return list(
        session.exec(
            select(ApprovalDecision)
            .where(ApprovalDecision.post_id == post_id)
            .order_by(ApprovalDecision.created_at, ApprovalDecision.id)
        ).all()
    )


def test_decision_is_saved_with_all_fields(session, owner, post):
    decision = ApprovalDecision(
        post_id=post.id, reviewer_id=owner.id, decision=Decision.REJECTED, comment="Too long"
    )
    session.add(decision)
    session.commit()
    session.refresh(decision)

    assert decision.id is not None
    assert decision.decision == Decision.REJECTED
    assert decision.comment == "Too long"
    assert decision.created_at is not None


def test_comment_is_optional_in_the_table(session, owner, post):
    session.add(ApprovalDecision(post_id=post.id, reviewer_id=owner.id, decision=Decision.APPROVED))
    session.commit()

    [saved] = _history(session, post.id)
    assert saved.comment is None


def test_deleting_the_post_deletes_its_history(session, owner, post):
    session.add(ApprovalDecision(post_id=post.id, reviewer_id=owner.id, decision=Decision.APPROVED))
    session.commit()
    post_id = post.id

    session.delete(post)
    session.commit()

    assert _history(session, post_id) == []


def test_deleting_the_reviewer_keeps_the_decision(session, owner, post):
    # Use a reviewer who does not own the brand, so deleting them leaves the brand alone.
    other = User(email="admin@example.com", hashed_password="x", role=Role.ADMIN)
    session.add(other)
    session.commit()
    session.add(ApprovalDecision(post_id=post.id, reviewer_id=other.id, decision=Decision.APPROVED))
    session.commit()

    session.delete(other)
    session.commit()
    session.expire_all()

    [saved] = _history(session, post.id)
    assert saved.reviewer_id is None
    assert saved.decision == Decision.APPROVED


def test_history_is_in_order_and_the_last_one_is_latest(session, owner, post):
    for decision, comment in [
        (Decision.REJECTED, "Add a price"),
        (Decision.REJECTED, "Shorter please"),
        (Decision.APPROVED, None),
    ]:
        session.add(
            ApprovalDecision(post_id=post.id, reviewer_id=owner.id, decision=decision, comment=comment)
        )
        session.commit()

    history = _history(session, post.id)
    assert [d.comment for d in history] == ["Add a price", "Shorter please", None]
    assert history[-1].decision == Decision.APPROVED


def test_decision_stores_the_lowercase_value(session, owner, post):
    session.add(ApprovalDecision(post_id=post.id, reviewer_id=owner.id, decision=Decision.APPROVED))
    session.commit()

    raw = session.connection().exec_driver_sql("SELECT decision FROM approval_decisions").scalar()
    assert raw == "approved"
