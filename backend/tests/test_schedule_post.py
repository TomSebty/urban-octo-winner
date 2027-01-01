"""Tests for scheduling approved posts (#185): PUT /posts/{id}/schedule and the month filter."""

from datetime import datetime, timedelta, timezone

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

SECRET = "test-secret-that-is-at-least-32-bytes-long"
NEXT_YEAR = datetime.now(timezone.utc).year + 1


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


def make_post(session, brand, author, status=PostStatus.APPROVED, scheduled_for=None, title="New coffee"):
    post = ContentPost(
        brand_id=brand.id, author_id=author.id, title=title, status=status, scheduled_for=scheduled_for
    )
    session.add(post)
    session.commit()
    session.refresh(post)
    return post


def schedule(client, post, user, when):
    return client.put(f"/posts/{post.id}/schedule", json={"scheduled_for": when}, headers=auth(user))


# --- PUT /posts/{id}/schedule ---


def test_owner_schedules_an_approved_post(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)

    # 10:00 in Israel (+02:00) is 08:00 UTC: it is saved and returned in UTC.
    response = schedule(client, post, owner, f"{NEXT_YEAR}-01-15T10:00:00+02:00")

    assert response.status_code == 200
    assert response.json()["scheduled_for"] == f"{NEXT_YEAR}-01-15T08:00:00Z"
    session.refresh(post)
    assert post.scheduled_for.replace(tzinfo=None) == datetime(NEXT_YEAR, 1, 15, 8, 0)


def test_owner_clears_the_schedule_with_null(client, session, brand, owner, creator):
    post = make_post(session, brand, creator, scheduled_for=datetime(NEXT_YEAR, 1, 15, 8, tzinfo=timezone.utc))

    response = schedule(client, post, owner, None)

    assert response.status_code == 200
    assert response.json()["scheduled_for"] is None


def test_owner_can_move_the_date(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)
    schedule(client, post, owner, f"{NEXT_YEAR}-01-15T08:00:00Z")

    response = schedule(client, post, owner, f"{NEXT_YEAR}-02-01T08:00:00Z")

    assert response.json()["scheduled_for"] == f"{NEXT_YEAR}-02-01T08:00:00Z"


def test_get_post_shows_the_schedule(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)
    schedule(client, post, owner, f"{NEXT_YEAR}-01-15T08:00:00Z")

    body = client.get(f"/posts/{post.id}", headers=auth(creator)).json()

    assert body["scheduled_for"] == f"{NEXT_YEAR}-01-15T08:00:00Z"


def test_new_post_is_not_scheduled(client, session, brand, creator):
    post = make_post(session, brand, creator, status=PostStatus.DRAFT)

    assert client.get(f"/posts/{post.id}", headers=auth(creator)).json()["scheduled_for"] is None


def test_past_date_gives_422(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()

    response = schedule(client, post, owner, yesterday)

    assert response.status_code == 422
    session.refresh(post)
    assert post.scheduled_for is None


def test_date_without_timezone_gives_422(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)

    assert schedule(client, post, owner, f"{NEXT_YEAR}-01-15T10:00:00").status_code == 422


def test_missing_key_gives_422(client, session, brand, owner, creator):
    post = make_post(session, brand, creator)

    response = client.put(f"/posts/{post.id}/schedule", json={}, headers=auth(owner))

    assert response.status_code == 422


@pytest.mark.parametrize("status", [PostStatus.DRAFT, PostStatus.PENDING, PostStatus.REJECTED])
def test_only_approved_posts_can_be_scheduled(client, session, brand, owner, creator, status):
    post = make_post(session, brand, creator, status=status)

    response = schedule(client, post, owner, f"{NEXT_YEAR}-01-15T08:00:00Z")

    assert response.status_code == 409
    assert response.json()["detail"] == "Only approved posts can be scheduled."


def test_creator_cannot_schedule(client, session, brand, creator):
    post = make_post(session, brand, creator)

    response = schedule(client, post, creator, f"{NEXT_YEAR}-01-15T08:00:00Z")

    assert response.status_code == 403
    assert response.json()["detail"] == "Only the brand owner can schedule posts."


def test_admin_cannot_schedule(client, session, brand, creator):
    post = make_post(session, brand, creator)
    admin = make_user(session, "admin@example.com", Role.ADMIN)

    assert schedule(client, post, admin, f"{NEXT_YEAR}-01-15T08:00:00Z").status_code == 403


def test_owner_of_another_brand_cannot_schedule(client, session, brand, creator):
    post = make_post(session, brand, creator)
    other = make_user(session, "other@example.com", Role.OWNER)

    assert schedule(client, post, other, f"{NEXT_YEAR}-01-15T08:00:00Z").status_code == 403


def test_unknown_post_gives_404(client, owner):
    response = client.put("/posts/999/schedule", json={"scheduled_for": None}, headers=auth(owner))

    assert response.status_code == 404


def test_schedule_without_login_gives_401(client, session, brand, creator):
    post = make_post(session, brand, creator)

    assert client.put(f"/posts/{post.id}/schedule", json={"scheduled_for": None}).status_code == 401


# --- GET /brands/{id}/posts?scheduled_after=...&scheduled_before=... ---


def titles(response) -> list[str]:
    return sorted(p["title"] for p in response.json())


def test_month_filter_returns_only_that_months_scheduled_posts(client, session, brand, creator):
    def at(month, day, hour=8):
        return datetime(NEXT_YEAR, month, day, hour, tzinfo=timezone.utc)

    make_post(session, brand, creator, title="dec", scheduled_for=datetime(NEXT_YEAR - 1, 12, 31, 8, tzinfo=timezone.utc))
    make_post(session, brand, creator, title="jan 1", scheduled_for=at(1, 1))
    make_post(session, brand, creator, title="jan 31", scheduled_for=at(1, 31))
    make_post(session, brand, creator, title="feb", scheduled_for=at(2, 1))
    make_post(session, brand, creator, title="not scheduled")

    response = client.get(
        f"/brands/{brand.id}/posts",
        params={"scheduled_after": f"{NEXT_YEAR}-01-01T00:00:00Z", "scheduled_before": f"{NEXT_YEAR}-02-01T00:00:00Z"},
        headers=auth(creator),
    )

    assert response.status_code == 200
    assert titles(response) == ["jan 1", "jan 31"]


def test_month_filter_uses_the_callers_timezone(client, session, brand, creator):
    # 23:30 UTC on Jan 31 is already Feb 1 in Israel (+02:00), so it belongs to Israel's February.
    make_post(session, brand, creator, title="late", scheduled_for=datetime(NEXT_YEAR, 1, 31, 23, 30, tzinfo=timezone.utc))

    # Israel's February starts at Jan 31 22:00 UTC.
    february = {"scheduled_after": f"{NEXT_YEAR}-01-31T22:00:00Z", "scheduled_before": f"{NEXT_YEAR}-02-28T22:00:00Z"}
    january = {"scheduled_after": f"{NEXT_YEAR - 1}-12-31T22:00:00Z", "scheduled_before": f"{NEXT_YEAR}-01-31T22:00:00Z"}

    assert titles(client.get(f"/brands/{brand.id}/posts", params=february, headers=auth(creator))) == ["late"]
    assert titles(client.get(f"/brands/{brand.id}/posts", params=january, headers=auth(creator))) == []


def test_posts_list_includes_scheduled_for(client, session, brand, creator):
    make_post(session, brand, creator, scheduled_for=datetime(NEXT_YEAR, 1, 15, 8, tzinfo=timezone.utc))

    [post] = client.get(f"/brands/{brand.id}/posts", headers=auth(creator)).json()

    assert post["scheduled_for"] == f"{NEXT_YEAR}-01-15T08:00:00Z"
