"""Tests for the auth dependencies (get_token_payload, require_roles)."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.auth import get_token_payload, require_roles
from app.core.security import JWT_ALGORITHM, create_access_token
from app.schemas.auth import Role, TokenPayload

SECRET = "test-secret-that-is-at-least-32-bytes-long"


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)


# A tiny app that exists only for these tests.
app = FastAPI()


@app.get("/me")
def me(payload: TokenPayload = Depends(get_token_payload)):
    return {"user_id": payload.user_id, "role": payload.role}


@app.get("/admin-only")
def admin_only(payload: TokenPayload = Depends(require_roles([Role.ADMIN]))):
    return {"ok": True}


@app.get("/brand-team")
def brand_team(
    payload: TokenPayload = Depends(require_roles([Role.OWNER, Role.CREATOR])),
):
    return {"ok": True}


client = TestClient(app)


def bearer(role: Role, user_id: int = 7) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id, role)}"}


def raw_token(claims: dict) -> dict[str, str]:
    """Sign arbitrary claims, to build tokens our app would never create."""
    token = jwt.encode(claims, SECRET, algorithm=JWT_ALGORITHM)
    return {"Authorization": f"Bearer {token}"}


def in_minutes(minutes: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)


# --- get_token_payload (401 cases) ---


def test_valid_token_returns_payload():
    response = client.get("/me", headers=bearer(Role.OWNER))
    assert response.status_code == 200
    assert response.json() == {"user_id": 7, "role": "owner"}


def test_missing_header_is_401():
    response = client.get("/me")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_non_bearer_scheme_is_401():
    response = client.get("/me", headers={"Authorization": "Basic abc123"})
    assert response.status_code == 401


def test_garbage_token_is_401():
    response = client.get("/me", headers={"Authorization": "Bearer not-a-token"})
    assert response.status_code == 401


def test_expired_token_is_401_with_message():
    headers = raw_token({"sub": "7", "role": "owner", "exp": in_minutes(-1)})
    response = client.get("/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["detail"] == "Token has expired."


def test_unknown_role_is_401():
    headers = raw_token({"sub": "7", "role": "superuser", "exp": in_minutes(5)})
    response = client.get("/me", headers=headers)
    assert response.status_code == 401


# --- require_roles (403 cases) ---


def test_admin_allowed_on_admin_route():
    assert client.get("/admin-only", headers=bearer(Role.ADMIN)).status_code == 200


@pytest.mark.parametrize("role", [Role.OWNER, Role.CREATOR])
def test_non_admins_blocked_from_admin_route(role):
    # DoD of #29: a creator is blocked from an admin-only route.
    assert client.get("/admin-only", headers=bearer(role)).status_code == 403


@pytest.mark.parametrize("role", [Role.OWNER, Role.CREATOR])
def test_brand_team_roles_allowed(role):
    assert client.get("/brand-team", headers=bearer(role)).status_code == 200


def test_role_not_in_list_is_403_even_for_admin():
    # Only the listed roles pass; admin is not added automatically.
    assert client.get("/brand-team", headers=bearer(Role.ADMIN)).status_code == 403


def test_no_token_on_protected_route_is_401_not_403():
    assert client.get("/admin-only").status_code == 401


def test_empty_roles_list_raises():
    with pytest.raises(ValueError):
        require_roles([])
