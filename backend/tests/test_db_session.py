import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlmodel import Session

from app.db import SessionDep, engine, get_session
from app.db.session import _normalize_url, build_engine
from app.main import app


def test_health_db_injects_working_session():
    with TestClient(app) as client:
        response = client.get("/health/db")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_connection_returned_to_pool_after_request():
    with TestClient(app) as client:
        for _ in range(5):
            assert client.get("/health/db").status_code == 200

    assert engine.pool.checkedout() == 0


def test_connection_returned_to_pool_when_route_raises():
    failing_app = FastAPI()

    @failing_app.get("/boom")
    def boom(session: SessionDep):
        session.connection().execute(text("SELECT 1"))
        raise RuntimeError("route failed")

    with TestClient(failing_app, raise_server_exceptions=False) as client:
        assert client.get("/boom").status_code == 500

    assert engine.pool.checkedout() == 0


def test_get_session_yields_session_and_closes_it():
    gen = get_session()
    session = next(gen)
    assert isinstance(session, Session)
    session.connection()
    assert engine.pool.checkedout() == 1

    with pytest.raises(StopIteration):
        next(gen)

    assert engine.pool.checkedout() == 0


def test_health_db_returns_503_when_database_unreachable(tmp_path):
    bad_engine = build_engine(f"sqlite:///{(tmp_path / 'missing' / 'x.db').as_posix()}")

    def broken_session():
        with Session(bad_engine) as session:
            yield session

    app.dependency_overrides[get_session] = broken_session
    try:
        with TestClient(app) as client:
            response = client.get("/health/db")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503


def test_postgres_engine_has_pool_settings():
    pg_engine = build_engine("postgresql://app:app@localhost:5432/app")

    assert pg_engine.dialect.driver == "psycopg"
    assert pg_engine.pool._pre_ping is True
    assert pg_engine.pool.size() == 5


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("postgres://u:p@h:5432/db", "postgresql+psycopg://u:p@h:5432/db"),
        ("postgresql://u:p@h:5432/db", "postgresql+psycopg://u:p@h:5432/db"),
        ("postgresql+psycopg://u:p@h:5432/db", "postgresql+psycopg://u:p@h:5432/db"),
        ("sqlite:///./local.db", "sqlite:///./local.db"),
    ],
)
def test_normalize_url(raw, expected):
    assert _normalize_url(raw) == expected
