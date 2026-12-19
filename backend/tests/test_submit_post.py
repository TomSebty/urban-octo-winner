"""Tests for POST /posts/{id}/submit (#86), with an in-memory SQLite DB."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.security import create_access_token
from app.db import get_session
from app.main import app
from app.models import Brand, ContentPost, PostStatus, User, UserBrandMembership
from app.schemas.auth import Role
from app.services.notifications import get_notification_service

SECRET = "test-secret-that-is-at-least-32-bytes-long"


class FakeNotifications:
    def __init__(self):
        self.calls = []

    def post_submitted(self, post, owner):
        self.calls.append((post.id, owner.email))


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
def notifications():
    return FakeNotifications()


@pytest.fixture
def client(session, notifications):
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_notification_service] = lambda: notifications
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


def add_creator(session, brand, email: str) -> User:
    creator = make_user(session, email, Role.CREATOR)
    session.add(UserBrandMembership(user_id=creator.id, brand_id=brand.id))
    session.commit()
    return creator


@pytest.fixture
def creator(session, brand):
    return add_creator(session, brand, "creator@example.com")


def make_post(session, brand, author, status=PostStatus.DRAFT) -> ContentPost:
    post = ContentPost(brand_id=brand.id, author_id=author.id, title="New coffee", status=status)
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


def test_author_submits_draft_and_it_becomes_pending(client, session, brand, creator):
    post = make_post(session, brand, creator)

    response = client.post(f"/posts/{post.id}/submit", headers=auth(creator))

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == post.id
    assert body["status"] == "pending"
    assert body["author_email"] == "creator@example.com"
    session.refresh(post)
    assert post.status == PostStatus.PENDING


def test_submit_notifies_the_brand_owner(client, session, brand, creator, notifications):
    post = make_post(session, brand, creator)

    client.post(f"/posts/{post.id}/submit", headers=auth(creator))

    assert notifications.calls == [(post.id, "owner@example.com")]


def test_rejected_post_can_be_submitted_again(client, session, brand, creator):
    post = make_post(session, brand, creator, status=PostStatus.REJECTED)

    response = client.post(f"/posts/{post.id}/submit", headers=auth(creator))

    assert response.status_code == 200
    assert response.json()["status"] == "pending"


@pytest.mark.parametrize("status", [PostStatus.PENDING, PostStatus.APPROVED])
def test_post_in_wrong_status_gives_409(client, session, brand, creator, notifications, status):
    post = make_post(session, brand, creator, status=status)

    response = client.post(f"/posts/{post.id}/submit", headers=auth(creator))

    assert response.status_code == 409
    assert notifications.calls == []
    session.refresh(post)
    assert post.status == status


def test_other_creator_on_the_brand_gets_403(client, session, brand, creator, notifications):
    post = make_post(session, brand, creator)
    teammate = add_creator(session, brand, "teammate@example.com")

    response = client.post(f"/posts/{post.id}/submit", headers=auth(teammate))

    assert response.status_code == 403
    assert response.json()["detail"] == "Only the post's author can submit it."
    assert notifications.calls == []
    session.refresh(post)
    assert post.status == PostStatus.DRAFT


def test_brand_owner_cannot_submit_a_creators_post(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)

    response = client.post(f"/posts/{post.id}/submit", headers=auth(owner))

    assert response.status_code == 403


def test_user_outside_the_brand_gets_403(client, session, brand, creator):
    post = make_post(session, brand, creator)
    stranger = make_user(session, "stranger@example.com", Role.CREATOR)

    response = client.post(f"/posts/{post.id}/submit", headers=auth(stranger))

    assert response.status_code == 403
    assert response.json()["detail"] == "You do not have access to this brand."


def test_unknown_post_gives_404(client, creator):
    response = client.post("/posts/999/submit", headers=auth(creator))

    assert response.status_code == 404


def test_submit_without_login_gives_401(client, session, brand, creator):
    post = make_post(session, brand, creator)

    response = client.post(f"/posts/{post.id}/submit")

    assert response.status_code == 401


def test_get_post_still_works(client, session, brand, creator):
    post = make_post(session, brand, creator)

    response = client.get(f"/posts/{post.id}", headers=auth(creator))

    assert response.status_code == 200
    assert response.json()["status"] == "draft"
