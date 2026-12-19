"""Tests for the create-admin command (#122)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

import app.cli as cli
from app.db import get_session
from app.main import app
from app.models import User
from app.schemas.auth import Role

SECRET = "test-secret-that-is-at-least-32-bytes-long"
PASSWORD = "admin-password"


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)


@pytest.fixture
def engine():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    return engine


@pytest.fixture
def session(engine):
    with Session(engine) as session:
        yield session


def type_passwords(monkeypatch, *answers):
    """Pretend the user typed these answers at the password prompts."""
    typed = iter(answers)
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(typed))


# --- create_admin (the logic) ---


def test_created_admin_can_log_in(session):
    # DoD of #122: the admin can log in.
    admin = cli.create_admin(session, "  Boss@Example.com ", PASSWORD)
    assert admin.role == Role.ADMIN
    assert admin.email == "boss@example.com"
    assert admin.hashed_password != PASSWORD

    app.dependency_overrides[get_session] = lambda: session
    try:
        client = TestClient(app)
        login = client.post(
            "/auth/login", json={"email": "boss@example.com", "password": PASSWORD}
        )
        assert login.status_code == 200
        token = login.json()["access_token"]
        me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.json()["role"] == "admin"
    finally:
        app.dependency_overrides.clear()


def test_existing_email_is_refused(session):
    session.add(User(email="dana@example.com", hashed_password="x", role=Role.OWNER))
    session.commit()
    with pytest.raises(cli.CliError, match="already exists"):
        cli.create_admin(session, "dana@example.com", PASSWORD)
    # The existing user was not turned into an admin.
    user = session.exec(select(User).where(User.email == "dana@example.com")).one()
    assert user.role == Role.OWNER


def test_bad_email_is_refused(session):
    with pytest.raises(cli.CliError, match="email"):
        cli.create_admin(session, "not-an-email", PASSWORD)


@pytest.mark.parametrize(
    "password",
    ["short", "a" * 73, "א" * 37],
    ids=["too-short", "73-bytes", "37-hebrew-letters"],
)
def test_bad_password_is_refused(session, password):
    with pytest.raises(cli.CliError, match="Password"):
        cli.create_admin(session, "boss@example.com", password)


# --- main (the full command, with fake typing) ---


def test_command_creates_admin(monkeypatch, engine, capsys):
    monkeypatch.setattr(cli, "engine", engine)
    type_passwords(monkeypatch, PASSWORD, PASSWORD)
    assert cli.main(["create-admin", "boss@example.com"]) == 0

    output = capsys.readouterr()
    assert "Created admin boss@example.com" in output.out
    assert PASSWORD not in output.out + output.err  # never echo the password
    with Session(engine) as session:
        assert session.exec(select(User)).one().role == Role.ADMIN


def test_mismatched_passwords_create_nothing(monkeypatch, engine, capsys):
    monkeypatch.setattr(cli, "engine", engine)
    type_passwords(monkeypatch, PASSWORD, "something-else")
    assert cli.main(["create-admin", "boss@example.com"]) == 1
    assert "do not match" in capsys.readouterr().err
    with Session(engine) as session:
        assert session.exec(select(User)).first() is None


def test_email_argument_is_required():
    with pytest.raises(SystemExit):
        cli.main(["create-admin"])
