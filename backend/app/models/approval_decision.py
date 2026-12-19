"""ApprovalDecision table (#85): the history of approve / reject decisions on a post.

Each row is one decision by a brand owner. The post's own `status` column
always matches its latest decision: the approve / reject routes (#87) save the
decision and update `post.status` in the same commit.

Example, the history of post 7, oldest first:

    session.exec(
        select(ApprovalDecision)
        .where(ApprovalDecision.post_id == 7)
        .order_by(ApprovalDecision.created_at, ApprovalDecision.id)
    ).all()
"""

from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import DateTime, func
from sqlalchemy import Enum as SAEnum
from sqlmodel import Field, SQLModel

MAX_COMMENT_LENGTH = 1000


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Decision(StrEnum):
    APPROVED = "approved"
    REJECTED = "rejected"


class ApprovalDecision(SQLModel, table=True):
    __tablename__ = "approval_decisions"

    id: int | None = Field(default=None, primary_key=True)
    # Deleting the post deletes its history.
    post_id: int = Field(foreign_key="content_posts.id", ondelete="CASCADE", index=True)
    # Keep the decision if the reviewer's account is deleted.
    reviewer_id: int | None = Field(default=None, foreign_key="users.id", ondelete="SET NULL")
    # Store the lowercase values ("approved"), not the member names ("APPROVED").
    decision: Decision = Field(
        sa_type=SAEnum(Decision, name="approval_decision", values_callable=lambda e: [m.value for m in e])
    )
    # Required on reject; the API (#87) checks that, the table allows empty.
    comment: str | None = Field(default=None, max_length=MAX_COMMENT_LENGTH)
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"server_default": func.now(), "nullable": False},
    )
