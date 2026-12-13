"""Tests for get_current_user, using an in-memory SQLite database."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.core.auth import CurrentUser
from app.core.security import JWT_ALGORITHM, create_access_token
from app.db import get_session
from app.models import User
from app.schemas.auth import Role

SECRET = "test-secret-that-is-at-least-32-bytes-long"


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)


@pytest.fixture
def session():
    # StaticPool keeps one connection, so the in-memory DB lives for the test.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(session):
    app = FastAPI()

    @app.get("/me")
    def me(user: CurrentUser, request: Request):
        return {
            "id": user.id,
            "email": user.email,
            "role": user.role,
            "state_email": request.state.user.email,
        }

    # Use the test session instead of the real Postgres one.
    app.dependency_overrides[get_session] = lambda: session
    return TestClient(app)


def add_user(session, email="dana@example.com", role=Role.OWNER) -> User:
    user = User(email=email, hashed_password="not-a-real-hash", role=role)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def bearer(user_id: int, role: Role = Role.OWNER) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id, role)}"}


def test_valid_token_returns_user_from_db(client, session):
    user = add_user(session)
    response = client.get("/me", headers=bearer(user.id))
    assert response.status_code == 200
    assert response.json() == {
        "id": user.id,
        "email": "dana@example.com",
        "role": "owner",
        "state_email": "dana@example.com",
    }


def test_role_comes_from_db_not_token(client, session):
    # The token still says owner, but the DB says creator: the DB wins.
    user = add_user(session, role=Role.CREATOR)
    response = client.get("/me", headers=bearer(user.id, role=Role.OWNER))
    assert response.json()["role"] == "creator"


def test_deleted_user_is_401(client, session):
    user = add_user(session)
    headers = bearer(user.id)
    session.delete(user)
    session.commit()
    response = client.get("/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["detail"] == "User no longer exists."


def test_unknown_user_id_is_401(client):
    response = client.get("/me", headers=bearer(999))
    assert response.status_code == 401


def test_missing_token_is_401(client):
    response = client.get("/me")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_expired_token_is_401(client, session):
    user = add_user(session)
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    token = jwt.encode(
        {"sub": str(user.id), "role": "owner", "exp": past},
        SECRET,
        algorithm=JWT_ALGORITHM,
    )
    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["detail"] == "Token has expired."


def test_non_numeric_sub_is_401(client):
    future = datetime.now(timezone.utc) + timedelta(minutes=5)
    token = jwt.encode(
        {"sub": "not-a-number", "role": "owner", "exp": future},
        SECRET,
        algorithm=JWT_ALGORITHM,
    )
    response = client.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
