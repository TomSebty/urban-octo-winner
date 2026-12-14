"""PastPost table: one post a brand published before, taken from an uploaded file."""

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Column, DateTime, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.brand import Brand


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PastPost(SQLModel, table=True):
    __tablename__ = "past_posts"

    id: int | None = Field(default=None, primary_key=True)
    # Past posts belong to the brand: deleting a brand deletes its past posts too.
    brand_id: int = Field(foreign_key="brands.id", ondelete="CASCADE", index=True)
    text: str = Field(sa_type=Text)
    # Row number in the uploaded file as Excel shows it (the header is row 1).
    source_row: int | None = Field(default=None)
    # The file's other columns for this row, e.g. {"date": "2025-01-01", "likes": "12"}.
    # Not called "metadata": SQLModel already uses that name for the table registry.
    extra_fields: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(
            JSON().with_variant(JSONB(), "postgresql"),
            nullable=False,
            server_default="{}",
        ),
    )
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
        # The database also fills it in for rows inserted outside the app.
        sa_column_kwargs={"server_default": func.now(), "nullable": False},
    )

    brand: "Brand" = Relationship(back_populates="past_posts")
