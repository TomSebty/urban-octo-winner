"""Tests for the admin routes (#92), using the real app and an in-memory SQLite DB."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.security import create_access_token
from app.db import get_session
from app.main import app
from app.models import User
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
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(session):
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_user(session, email: str, role: Role) -> User:
    user = User(email=email, hashed_password="secret-hash", role=role)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def auth(user: User) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role)}"}


@pytest.fixture
def users(session) -> dict[str, User]:
    """An admin, an owner and a creator, created in this order."""
    return {
        "admin": make_user(session, "boss@example.com", Role.ADMIN),
        "owner": make_user(session, "dana@example.com", Role.OWNER),
        "creator": make_user(session, "noa@example.com", Role.CREATOR),
    }


def list_users(client, user, **params):
    return client.get("/admin/users", headers=auth(user), params=params)


# --- Who may call it ---


@pytest.mark.parametrize("role", ["owner", "creator"])
def test_non_admins_get_403(client, users, role):
    # DoD of #92: non-admin 403.
    assert list_users(client, users[role]).status_code == 403


def test_no_token_is_401(client, users):
    assert client.get("/admin/users").status_code == 401


# --- What it returns ---


def test_admin_sees_all_users_in_order(client, users):
    response = list_users(client, users["admin"])
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert [u["email"] for u in body["items"]] == [
        "boss@example.com",
        "dana@example.com",
        "noa@example.com",
    ]
    assert body["items"][1] == {
        "id": users["owner"].id,
        "email": "dana@example.com",
        "role": "owner",
    }


def test_password_hash_is_never_returned(client, users):
    response = list_users(client, users["admin"])
    assert "hashed_password" not in response.text
    assert "secret-hash" not in response.text


# --- Search ---


def test_search_is_case_insensitive(client, users):
    body = list_users(client, users["admin"], search="  DANA ").json()
    assert body["total"] == 1
    assert body["items"][0]["email"] == "dana@example.com"


def test_search_matches_part_of_email(client, users):
    body = list_users(client, users["admin"], search="example.com").json()
    assert body["total"] == 3


def test_search_wildcards_are_plain_text(client, users):
    # In SQL LIKE, % means "anything". It must not match every user.
    assert list_users(client, users["admin"], search="%").json()["total"] == 0
    assert list_users(client, users["admin"], search="_").json()["total"] == 0


def test_search_without_matches(client, users):
    body = list_users(client, users["admin"], search="nobody").json()
    assert body == {"items": [], "total": 0, "limit": 20, "offset": 0}


# --- Pagination ---


def test_pages(client, users):
    first = list_users(client, users["admin"], limit=2, offset=0).json()
    second = list_users(client, users["admin"], limit=2, offset=2).json()
    assert [u["email"] for u in first["items"]] == ["boss@example.com", "dana@example.com"]
    assert [u["email"] for u in second["items"]] == ["noa@example.com"]
    # total counts all matching users, not just this page.
    assert first["total"] == second["total"] == 3


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 101}, {"offset": -1}],
    ids=["limit-0", "limit-101", "negative-offset"],
)
def test_bad_paging_is_422(client, users, params):
    assert list_users(client, users["admin"], **params).status_code == 422
