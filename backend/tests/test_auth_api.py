"""Auth API integration tests (#34): register -> login -> protected routes.

These go through the real app (`app.main.app`) over HTTP, the way the
frontend does, with an in-memory SQLite DB that starts empty for every test.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.db import get_session
from app.main import app
from app.models import User

SECRET = "test-secret-that-is-at-least-32-bytes-long"
EMAIL = "dana@example.com"
PASSWORD = "correct-password"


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


def register(client, email=EMAIL, password=PASSWORD, role="owner"):
    return client.post(
        "/auth/register", json={"email": email, "password": password, "role": role}
    )


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# --- The full happy path ---


def test_register_login_and_call_protected_route(client):
    created = register(client, role="creator")
    assert created.status_code == 201
    assert created.json()["email"] == EMAIL
    assert created.json()["role"] == "creator"

    token = login(client).json()["access_token"]

    me = client.get("/auth/me", headers=bearer(token))
    assert me.status_code == 200
    assert me.json() == created.json()


def test_password_is_stored_hashed(client, session):
    register(client)
    user = session.exec(select(User).where(User.email == EMAIL)).one()
    assert user.hashed_password != PASSWORD
    assert "password" not in register(client, email="other@example.com").json()


def test_email_case_and_spaces_dont_matter(client):
    register(client, email="  Dana@Example.COM ")
    assert login(client, email="DANA@example.com").status_code == 200


# --- Register errors ---


def test_duplicate_email_is_409(client):
    register(client)
    response = register(client, email="DANA@example.com")
    assert response.status_code == 409


def test_cannot_register_as_admin(client):
    assert register(client, role="admin").status_code == 422


@pytest.mark.parametrize(
    "password",
    [
        "short",  # under 8 characters
        "a" * 73,  # 73 bytes, over bcrypt's limit
        "א" * 37,  # 37 Hebrew letters = 74 bytes
    ],
    ids=["too-short", "73-english-letters", "37-hebrew-letters"],
)
def test_bad_password_is_422(client, password):
    assert register(client, password=password).status_code == 422


def test_long_password_is_422_not_500(client):
    # Regression: 100-character passwords used to crash the server (500).
    response = register(client, password="b" * 100)
    assert response.status_code == 422
    assert "72 bytes" in response.text


def test_password_at_byte_limit_works_end_to_end(client):
    hebrew_72_bytes = "ש" * 36
    assert register(client, password=hebrew_72_bytes).status_code == 201
    assert login(client, password=hebrew_72_bytes).status_code == 200


# --- Login errors ---


def test_wrong_password_is_401(client):
    register(client)
    assert login(client, password="wrong-password").status_code == 401


def test_unknown_email_is_401(client):
    assert login(client, email="nobody@example.com").status_code == 401


# --- Protected routes ---


def test_protected_route_without_token_is_401(client):
    assert client.get("/auth/me").status_code == 401


def test_protected_route_with_bad_token_is_401(client):
    assert client.get("/auth/me", headers=bearer("not-a-token")).status_code == 401


def test_token_stops_working_after_user_is_deleted(client, session):
    register(client)
    token = login(client).json()["access_token"]
    user = session.exec(select(User).where(User.email == EMAIL)).one()
    session.delete(user)
    session.commit()
    assert client.get("/auth/me", headers=bearer(token)).status_code == 401


def test_other_protected_routes_need_a_token(client):
    # Routes from other teammates use the same CurrentUser dependency.
    assert client.get("/brands").status_code == 401
