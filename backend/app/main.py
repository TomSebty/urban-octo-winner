import logging
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db import SessionDep
from app.routes.admin import router as admin_router
from app.routes.auth import router as auth_router
from app.routes.brands import router as brands_router
from app.routes.ingest import router as ingest_router
from app.routes.posts import router as posts_router


def _show_app_logs() -> None:
    # Print our own INFO lines (admin audit, notification stub) in the server output.
    # Only "app.*" loggers, so libraries stay quiet.
    app_logger = logging.getLogger("app")
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s - %(message)s"))
        app_logger.addHandler(handler)
        app_logger.setLevel(logging.INFO)


_show_app_logs()

app = FastAPI(title="BrandVoice API")

# Frontend addresses allowed to call the API from a browser (comma-separated).
cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in cors_origins.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(brands_router)
app.include_router(ingest_router)
app.include_router(posts_router)
app.include_router(admin_router)


@app.get("/health/db")
def health_db(session: SessionDep) -> dict[str, str]:
    """Checks that a session can be injected and reach the database."""
    try:
        session.connection().execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok"}


@app.get("/health")
def health() -> dict[str, str]:
    """Checks that the API is up. Does not touch the database."""
    return {"status": "ok"}