"""Auth types shared by routes, models and the JWT helpers (single source of truth for RBAC)."""

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.security import MAX_PASSWORD_BYTES


class Role(StrEnum):
    """User roles for role-based access control.

    Values are the lowercase strings stored in the database and in the JWT
    `role` claim. Being a `StrEnum`, a `Role` can be passed anywhere a plain
    string is expected, e.g. `create_access_token(user.id, Role.OWNER)`.
    """

    OWNER = "owner"
    """Owns a brand: manages its brand voice, settings and creators."""

    CREATOR = "creator"
    """Creates and edits content for the brand they belong to."""

    ADMIN = "admin"
    """Platform administrator with access across all brands."""


class TokenPayload(BaseModel):
    """Claims inside an access token, as made by `create_access_token`.

    Build it from decoded claims: `TokenPayload.model_validate(decode_access_token(token))`.
    """

    sub: str = Field(description="The user's id, as a string (JWT standard).")
    role: Role
    brand_id: int | None = Field(
        default=None, description="The brand the token is scoped to, if any."
    )
    iat: datetime | None = Field(default=None, description="Issued-at time (UTC).")
    exp: datetime = Field(description="Expiry time (UTC).")

    @property
    def user_id(self) -> int:
        """The user's id as an int."""
        return int(self.sub)


class LoginRequest(BaseModel):
    """Body of the login request."""

    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")
    password: str = Field(min_length=1)


class RegisterRequest(BaseModel):
    """Body of the sign-up request. Admins are not created through sign-up."""

    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)
    role: Literal[Role.OWNER, Role.CREATOR]

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        # Stored lowercase, because login looks the email up in lowercase.
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        # bcrypt only accepts 72 bytes. Without this check a longer password
        # crashes hash_password with a 500. Hebrew letters are 2 bytes each.
        if len(value.encode("utf-8")) > MAX_PASSWORD_BYTES:
            raise ValueError(
                f"Password must be at most {MAX_PASSWORD_BYTES} bytes "
                "(72 English letters or about 36 Hebrew letters)."
            )
        return value


class UserOut(BaseModel):
    """A user as the API shows it: never the password hash."""

    id: int
    email: str
    role: Role
    # The brand chosen with POST /brands/{id}/switch (#106), while the user can
    # still access it. None until a brand is chosen.
    active_brand_id: int | None = None


class TokenResponse(BaseModel):
    """Body of a successful login response (OAuth2 bearer token format)."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
