"""Password hashing (bcrypt) and access-token (JWT) helpers."""

import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

# bcrypt only uses the first 72 bytes of a password.
MAX_PASSWORD_BYTES = 72


class PasswordTooLongError(ValueError):
    """Raised when a password is longer than bcrypt's 72-byte limit."""


def hash_password(password: str) -> str:
    """Return a salted bcrypt hash of the password."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > MAX_PASSWORD_BYTES:
        raise PasswordTooLongError(
            f"Password must be at most {MAX_PASSWORD_BYTES} bytes."
        )
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, hashed_password: str) -> bool:
    """Return True if the password matches the hash, otherwise False."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > MAX_PASSWORD_BYTES:
        return False
    try:
        return bcrypt.checkpw(password_bytes, hashed_password.encode("ascii"))
    except ValueError:
        # A malformed hash means the password can't match it.
        return False


JWT_ALGORITHM = "HS256"
DEFAULT_EXPIRE_MINUTES = 60


class InvalidTokenError(Exception):
    """Raised when a token is malformed, tampered with, or wrongly signed."""


class TokenExpiredError(InvalidTokenError):
    """Raised when a token's expiry time has passed."""


def _get_secret() -> str:
    secret = os.getenv("JWT_SECRET")
    if not secret:
        raise RuntimeError("JWT_SECRET environment variable is not set.")
    return secret


def _get_expire_minutes() -> int:
    return int(os.getenv("JWT_EXPIRE_MINUTES", DEFAULT_EXPIRE_MINUTES))


def create_access_token(
    user_id: int, role: str, brand_id: int | None = None
) -> str:
    """Return a signed JWT for the user."""
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=_get_expire_minutes()),
    }
    if brand_id is not None:
        claims["brand_id"] = brand_id
    return jwt.encode(claims, _get_secret(), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Return the token's claims, or raise if it is expired or invalid."""
    try:
        return jwt.decode(
            token,
            _get_secret(),
            algorithms=[JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError("Token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise InvalidTokenError("Token is invalid.") from exc
