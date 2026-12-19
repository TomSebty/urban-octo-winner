"""Auth routes: register (#26), login (#27), and who am I."""

from functools import cache

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlmodel import select

from app.core.auth import CurrentUser
from app.core.security import create_access_token, hash_password, verify_password
from app.db import SessionDep
from app.models import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut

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


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, session: SessionDep) -> UserOut:
    """Create a brand owner or content creator account."""
    email = body.email.strip().lower()
    duplicate = HTTPException(status.HTTP_409_CONFLICT, detail="This email is already registered.")
    if session.exec(select(User).where(User.email == email)).first():
        raise duplicate
    user = User(email=email, hashed_password=hash_password(body.password), role=body.role)
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        # Two sign-ups with the same email at the same moment.
        session.rollback()
        raise duplicate from None
    session.refresh(user)
    return UserOut(id=user.id, email=user.email, role=user.role)


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    """The logged-in user."""
    return UserOut(id=user.id, email=user.email, role=user.role)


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
    # Checked only after the password, so a stranger can't learn the account
    # exists or is blocked.
    if user.is_blocked:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="This account is blocked.")
    return TokenResponse(access_token=create_access_token(user.id, user.role))
