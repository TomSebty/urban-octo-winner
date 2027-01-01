"""ContentPost table (#53): a post the AI generated for a brand, starting as a draft."""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Column, DateTime, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class PostFormat(StrEnum):
    # Same values as PostType in app/ai/graph/builder.py.
    TEXT = "text"
    CAROUSEL = "carousel"
    IMAGE = "image"
    REEL = "reel"


class PostStatus(StrEnum):
    DRAFT = "draft"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


def _enum(enum: type[StrEnum], name: str) -> SAEnum:
    # Store the lowercase values ("draft"), not the member names ("DRAFT").
    return SAEnum(enum, name=name, values_callable=lambda e: [m.value for m in e])


class ContentPost(SQLModel, table=True):
    __tablename__ = "content_posts"

    id: int | None = Field(default=None, primary_key=True)
    brand_id: int = Field(foreign_key="brands.id", ondelete="CASCADE", index=True)
    # Keep the post if its author's account is deleted.
    author_id: int | None = Field(default=None, foreign_key="users.id", ondelete="SET NULL")
    format: PostFormat = Field(default=PostFormat.TEXT, sa_type=_enum(PostFormat, "post_format"))
    status: PostStatus = Field(default=PostStatus.DRAFT, sa_type=_enum(PostStatus, "post_status"))
    title: str = Field(max_length=200)
    # The generated content, e.g. {"hook": ..., "body": ..., "cta": ...} for a text post.
    body_json: dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSON().with_variant(JSONB(), "postgresql"), nullable=False),
    )
    # When the owner plans to publish it (#185). Only approved posts are scheduled; None = not scheduled.
    # Indexed: the calendar (#111) asks for one month at a time.
    scheduled_for: datetime | None = Field(default=None, sa_type=DateTime(timezone=True), index=True)
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"server_default": func.now(), "nullable": False},
    )
    updated_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"server_default": func.now(), "nullable": False, "onupdate": _utc_now},
    )
