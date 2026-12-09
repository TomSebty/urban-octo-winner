"""Database engine and the per-request session dependency.

Usage in a route:

    from app.db import SessionDep

    @router.get("/items")
    def list_items(session: SessionDep): ...
"""

import os
from collections.abc import Iterator
from typing import Annotated, Any

from dotenv import load_dotenv
from fastapi import Depends
from sqlalchemy import Engine
from sqlalchemy.engine import make_url
from sqlmodel import Session, create_engine

# Loads backend/.env (if present) without overriding real environment variables.
load_dotenv()

# Matches the local Postgres from infra/docker-compose.yml.
DEFAULT_DATABASE_URL = "postgresql+psycopg://app:app@localhost:5432/app"


def _normalize_url(url: str) -> str:
    """Use the psycopg (v3) driver for plain postgres:// / postgresql:// URLs.

    Without this, SQLAlchemy would default to psycopg2, which is not installed.
    """
    parsed = make_url(url.replace("postgres://", "postgresql://", 1))
    if parsed.drivername == "postgresql":
        parsed = parsed.set(drivername="postgresql+psycopg")
    return parsed.render_as_string(hide_password=False)


def build_engine(url: str) -> Engine:
    url = _normalize_url(url)
    options: dict[str, Any] = {
        # Test each pooled connection before use, so a dropped connection
        # (DB restart, idle timeout) is replaced instead of failing the request.
        "pool_pre_ping": True,
        "echo": os.getenv("DB_ECHO", "false").lower() == "true",
    }
    if make_url(url).get_backend_name() != "sqlite":
        options |= {
            "pool_size": int(os.getenv("DB_POOL_SIZE", "5")),
            "max_overflow": int(os.getenv("DB_MAX_OVERFLOW", "10")),
            "pool_timeout": int(os.getenv("DB_POOL_TIMEOUT", "30")),
            # Recycle connections before servers/proxies drop idle ones.
            "pool_recycle": int(os.getenv("DB_POOL_RECYCLE", "1800")),
        }
    return create_engine(url, **options)


DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
engine = build_engine(DATABASE_URL)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed afterwards.

    The `with` block closes the session (returning its connection to the pool)
    once the response is done, even if the route raised. Uncommitted work is
    rolled back on close, so routes must call `session.commit()` themselves.
    """
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
