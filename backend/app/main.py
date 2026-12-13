from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.db import SessionDep
from app.routes.auth import router as auth_router

app = FastAPI(title="BrandVoice API")
app.include_router(auth_router)


@app.get("/health/db")
def health_db(session: SessionDep) -> dict[str, str]:
    """Checks that a session can be injected and reach the database."""
    try:
        session.connection().execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc
    return {"status": "ok"}
