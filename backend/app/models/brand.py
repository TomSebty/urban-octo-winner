"""Brand table: a business the app learns from and writes posts for."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Text, func
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.banned_word import BannedWord
    from app.models.past_post import PastPost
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

    # Brand profile (#35): free text the owner fills in, empty until then.
    # Kept on the brand itself, so brand and profile are always 1:1.
    business_type: str | None = Field(default=None, max_length=100)
    tone: str | None = Field(default=None, sa_type=Text)
    audience: str | None = Field(default=None, sa_type=Text)

    owner: "User" = Relationship(back_populates="brands")
    banned_words: list["BannedWord"] = Relationship(
        back_populates="brand",
        # Same delete behavior as past_posts below.
        sa_relationship_kwargs={"cascade": "all, delete-orphan", "passive_deletes": True},
    )
    past_posts: list["PastPost"] = Relationship(
        back_populates="brand",
        sa_relationship_kwargs={
            # Deleting a brand deletes its past posts. Posts already loaded in
            # the session are deleted by the ORM; the rest are removed by the
            # database's ON DELETE CASCADE without loading them first.
            "cascade": "all, delete-orphan",
            "passive_deletes": True,
        },
    )
