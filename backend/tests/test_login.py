"""Tests for POST /auth/login, using the real app and an in-memory SQLite DB."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

import app.routes.auth as auth_routes
from app.core.security import decode_access_token, hash_password
from app.db import get_session
from app.main import app
from app.models import User
from app.schemas.auth import Role

SECRET = "test-secret-that-is-at-least-32-bytes-long"
PASSWORD = "correct-password"


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)


@pytest.fixture
def session():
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
    app.dependency_overrides[get_session] = lambda: session
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def user(session) -> User:
    user = User(
        email="dana@example.com",
        hashed_password=hash_password(PASSWORD),
        role=Role.CREATOR,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def login(client, email, password):
    return client.post("/auth/login", json={"email": email, "password": password})


def test_login_returns_token_for_the_user(client, user):
    response = login(client, "dana@example.com", PASSWORD)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    claims = decode_access_token(body["access_token"])
    assert claims["sub"] == str(user.id)
    assert claims["role"] == "creator"


def test_email_is_case_insensitive(client, user):
    assert login(client, "Dana@Example.COM", PASSWORD).status_code == 200


def test_wrong_password_is_401(client, user):
    response = login(client, "dana@example.com", "wrong-password")
    assert response.status_code == 401
    assert response.json()["detail"] == auth_routes.INVALID_CREDENTIALS


def test_unknown_email_gives_same_401(client, user):
    wrong_password = login(client, "dana@example.com", "wrong-password")
    unknown_email = login(client, "nobody@example.com", PASSWORD)
    assert unknown_email.status_code == 401
    # Identical response, so it doesn't reveal which emails exist.
    assert unknown_email.json() == wrong_password.json()


def test_unknown_email_still_checks_a_password(client, monkeypatch):
    # Doing the password check anyway keeps the response time the same.
    calls = []

    def spy(password, hashed):
        calls.append(hashed)
        return False

    monkeypatch.setattr(auth_routes, "verify_password", spy)
    login(client, "nobody@example.com", PASSWORD)
    assert calls == [auth_routes._dummy_hash()]


@pytest.mark.parametrize(
    "body",
    [
        {"email": "dana@example.com"},
        {"password": PASSWORD},
        {"email": "not-an-email", "password": PASSWORD},
        {"email": "dana@example.com", "password": ""},
    ],
)
def test_invalid_body_is_422(client, body):
    assert client.post("/auth/login", json=body).status_code == 422


def test_login_route_is_in_the_api_docs(client):
    assert "/auth/login" in client.get("/openapi.json").json()["paths"]
