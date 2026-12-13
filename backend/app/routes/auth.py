"""Auth routes: login (#27). Registration (#26) goes in this router too."""

from functools import cache

from fastapi import APIRouter, HTTPException, status
from sqlmodel import select

from app.core.security import create_access_token, hash_password, verify_password
from app.db import SessionDep
from app.models import User
from app.schemas.auth import LoginRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])

# Same message for "no such email" and "wrong password", so the response
# doesn't reveal which emails are registered.
INVALID_CREDENTIALS = "Incorrect email or password."


@cache
def _dummy_hash() -> str:
    """A real bcrypt hash to check against when the email is unknown.

    Checking a password takes a noticeable amount of time. Doing the same
    work for unknown emails keeps the response time from revealing whether
    an email is registered. Cached, so it is only computed once.
    """
    return hash_password("dummy-password-for-timing")


@router.post("/login")
def login(body: LoginRequest, session: SessionDep) -> TokenResponse:
    """Check email and password, and return an access token."""
    email = body.email.strip().lower()
    user = session.exec(select(User).where(User.email == email)).first()

    hashed = user.hashed_password if user else _dummy_hash()
    password_ok = verify_password(body.password, hashed)

    if user is None or not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=INVALID_CREDENTIALS,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenResponse(access_token=create_access_token(user.id, user.role))
