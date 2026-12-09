"""Password hashing helpers built on bcrypt."""

import bcrypt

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
