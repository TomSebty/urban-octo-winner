"""Tests for the admin routes (#92, #93), using the real app and an in-memory SQLite DB."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.security import create_access_token, hash_password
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
        "is_blocked": False,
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


# --- Blocking (#93) ---

PASSWORD = "dana-password"


def block(client, admin, user_id):
    return client.post(f"/admin/users/{user_id}/block", headers=auth(admin))


def unblock(client, admin, user_id):
    return client.post(f"/admin/users/{user_id}/unblock", headers=auth(admin))


def login(client, email="dana@example.com", password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


@pytest.fixture
def dana(session, users) -> User:
    """The owner, with a real password so she can log in."""
    owner = users["owner"]
    owner.hashed_password = hash_password(PASSWORD)
    session.add(owner)
    session.commit()
    return owner


def test_blocked_user_cannot_log_in(client, users, dana):
    # DoD of #93: blocked user login 403.
    assert login(client).status_code == 200
    response = block(client, users["admin"], dana.id)
    assert response.status_code == 200
    assert response.json()["is_blocked"] is True

    blocked = login(client)
    assert blocked.status_code == 403
    assert blocked.json()["detail"] == "This account is blocked."


def test_wrong_password_on_blocked_account_still_says_incorrect(client, users, dana):
    # A stranger without the password can't learn the account is blocked.
    block(client, users["admin"], dana.id)
    response = login(client, password="wrong-password")
    assert response.status_code == 401
    assert "blocked" not in response.text


def test_existing_token_stops_working_after_block(client, users, dana):
    token = login(client).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/auth/me", headers=headers).status_code == 200

    block(client, users["admin"], dana.id)
    response = client.get("/auth/me", headers=headers)
    # 401, so the frontend logs the user out.
    assert response.status_code == 401
    assert response.json()["detail"] == "This account is blocked."


def test_unblock_lets_user_log_in_again(client, users, dana):
    block(client, users["admin"], dana.id)
    response = unblock(client, users["admin"], dana.id)
    assert response.status_code == 200
    assert response.json()["is_blocked"] is False
    assert login(client).status_code == 200


def test_list_shows_blocked_status(client, users):
    block(client, users["admin"], users["creator"].id)
    items = list_users(client, users["admin"]).json()["items"]
    assert {u["email"]: u["is_blocked"] for u in items} == {
        "boss@example.com": False,
        "dana@example.com": False,
        "noa@example.com": True,
    }


def test_blocking_twice_is_fine(client, users):
    assert block(client, users["admin"], users["creator"].id).status_code == 200
    assert block(client, users["admin"], users["creator"].id).status_code == 200


def test_admin_cannot_block_themselves(client, users):
    response = block(client, users["admin"], users["admin"].id)
    assert response.status_code == 400
    assert list_users(client, users["admin"]).status_code == 200  # still in


def test_unknown_user_is_404(client, users):
    assert block(client, users["admin"], 999).status_code == 404
    assert unblock(client, users["admin"], 999).status_code == 404


@pytest.mark.parametrize("role", ["owner", "creator"])
def test_only_admins_can_block(client, users, role):
    target = users["creator" if role == "owner" else "owner"]
    assert block(client, users[role], target.id).status_code == 403
    assert unblock(client, users[role], target.id).status_code == 403


def test_block_and_unblock_are_audit_logged(client, users, caplog):
    admin, creator = users["admin"], users["creator"]
    with caplog.at_level(logging.INFO, logger="app.routes.admin"):
        block(client, admin, creator.id)
        unblock(client, admin, creator.id)
    assert f"Admin {admin.id} blocked user {creator.id}" in caplog.text
    assert f"Admin {admin.id} unblocked user {creator.id}" in caplog.text
    # Ids only: no email addresses in the log.
    assert "@" not in caplog.text
