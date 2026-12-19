"""Tests for POST /posts/{id}/approve and /reject (#87), with an in-memory SQLite DB."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.security import create_access_token
from app.db import get_session
from app.main import app
from app.models import (
    ApprovalDecision,
    Brand,
    ContentPost,
    Decision,
    PostStatus,
    User,
    UserBrandMembership,
)
from app.schemas.auth import Role

SECRET = "test-secret-that-is-at-least-32-bytes-long"


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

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


@pytest.fixture
def creator(session, brand):
    creator = make_user(session, "creator@example.com", Role.CREATOR)
    session.add(UserBrandMembership(user_id=creator.id, brand_id=brand.id))
    session.commit()
    return creator


def make_post(session, brand, author, status=PostStatus.PENDING) -> ContentPost:
    post = ContentPost(brand_id=brand.id, author_id=author.id, title="New coffee", status=status)
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


def history(session, post) -> list[ApprovalDecision]:
    return list(
        session.exec(
            select(ApprovalDecision)
            .where(ApprovalDecision.post_id == post.id)
            .order_by(ApprovalDecision.id)
        ).all()
    )


# --- approve ---


def test_owner_approves_without_a_body(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)

    response = client.post(f"/posts/{post.id}/approve", headers=auth(owner))

    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    session.refresh(post)
    assert post.status == PostStatus.APPROVED
    [decision] = history(session, post)
    assert decision.decision == Decision.APPROVED
    assert decision.reviewer_id == owner.id
    assert decision.comment is None


def test_owner_approves_with_a_comment(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)

    response = client.post(
        f"/posts/{post.id}/approve", json={"comment": "  Great!  "}, headers=auth(owner)
    )

    assert response.status_code == 200
    assert response.json()["last_review_comment"] == "Great!"


def test_blank_approve_comment_is_saved_as_none(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)

    client.post(f"/posts/{post.id}/approve", json={"comment": "   "}, headers=auth(owner))

    [decision] = history(session, post)
    assert decision.comment is None


# --- reject ---


def test_owner_rejects_with_a_comment(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)

    response = client.post(
        f"/posts/{post.id}/reject", json={"comment": " Add the price "}, headers=auth(owner)
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "rejected"
    assert body["last_review_comment"] == "Add the price"
    [decision] = history(session, post)
    assert decision.decision == Decision.REJECTED
    assert decision.comment == "Add the price"


@pytest.mark.parametrize("payload", [None, {}, {"comment": ""}, {"comment": "   "}])
def test_reject_without_a_comment_gives_422(client, session, brand, owner, creator, payload):
    post = make_post(session, brand, creator)

    response = client.post(f"/posts/{post.id}/reject", json=payload, headers=auth(owner))

    assert response.status_code == 422
    session.refresh(post)
    assert post.status == PostStatus.PENDING
    assert history(session, post) == []


def test_comment_longer_than_1000_gives_422(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)

    response = client.post(
        f"/posts/{post.id}/reject", json={"comment": "x" * 1001}, headers=auth(owner)
    )

    assert response.status_code == 422


# --- who may review, and when ---


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_creator_cannot_review(client, session, brand, creator, action):
    post = make_post(session, brand, creator)

    response = client.post(
        f"/posts/{post.id}/{action}", json={"comment": "ok"}, headers=auth(creator)
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Only the brand owner can review posts."


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_admin_cannot_review_but_can_read(client, session, brand, creator, action):
    post = make_post(session, brand, creator)
    admin = make_user(session, "admin@example.com", Role.ADMIN)

    response = client.post(f"/posts/{post.id}/{action}", json={"comment": "ok"}, headers=auth(admin))

    assert response.status_code == 403
    assert client.get(f"/posts/{post.id}", headers=auth(admin)).status_code == 200


def test_owner_of_another_brand_cannot_review(client, session, brand, creator):
    post = make_post(session, brand, creator)
    other_owner = make_user(session, "other@example.com", Role.OWNER)

    response = client.post(f"/posts/{post.id}/approve", headers=auth(other_owner))

    assert response.status_code == 403


@pytest.mark.parametrize("status", [PostStatus.DRAFT, PostStatus.APPROVED, PostStatus.REJECTED])
@pytest.mark.parametrize("action", ["approve", "reject"])
def test_post_not_pending_gives_409(client, session, brand, owner, creator, status, action):
    post = make_post(session, brand, creator, status=status)

    response = client.post(f"/posts/{post.id}/{action}", json={"comment": "ok"}, headers=auth(owner))

    assert response.status_code == 409
    assert history(session, post) == []


def test_unknown_post_gives_404(client, owner):
    response = client.post("/posts/999/approve", headers=auth(owner))

    assert response.status_code == 404


def test_review_without_login_gives_401(client, session, brand, creator):
    post = make_post(session, brand, creator)

    assert client.post(f"/posts/{post.id}/approve").status_code == 401


# --- the whole flow ---


def test_reject_fix_resubmit_approve(client, session, brand, owner, creator):
    post = make_post(session, brand, creator, status=PostStatus.DRAFT)

    client.post(f"/posts/{post.id}/submit", headers=auth(creator))
    client.post(f"/posts/{post.id}/reject", json={"comment": "Add the price"}, headers=auth(owner))

    seen_by_creator = client.get(f"/posts/{post.id}", headers=auth(creator)).json()
    assert seen_by_creator["status"] == "rejected"
    assert seen_by_creator["last_review_comment"] == "Add the price"

    client.post(f"/posts/{post.id}/submit", headers=auth(creator))
    response = client.post(f"/posts/{post.id}/approve", headers=auth(owner))

    assert response.json()["status"] == "approved"
    assert response.json()["last_review_comment"] is None
    assert [d.decision for d in history(session, post)] == [Decision.REJECTED, Decision.APPROVED]


def test_new_post_has_no_review_comment(client, session, brand, creator):
    post = make_post(session, brand, creator, status=PostStatus.DRAFT)

    body = client.get(f"/posts/{post.id}", headers=auth(creator)).json()

    assert body["last_review_comment"] is None
