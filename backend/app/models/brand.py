"""Brand table: a business the app learns from and writes posts for."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, func
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.user import User


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Brand(SQLModel, table=True):
    __tablename__ = "brands"

    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=100)
    # No ON DELETE rule: a user who still owns brands cannot be deleted.
    owner_user_id: int = Field(foreign_key="users.id", index=True)
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
        # The database also fills it in for rows inserted outside the app.
        sa_column_kwargs={"server_default": func.now(), "nullable": False},
    )

    owner: "User" = Relationship(back_populates="brands")
