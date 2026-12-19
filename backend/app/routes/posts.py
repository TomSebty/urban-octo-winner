"""Post routes: read one post (#116), submit it for approval (#86), approve / reject it (#87)."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlmodel import select

from app.core.auth import CurrentUser
from app.db import SessionDep
from app.models import ApprovalDecision, Brand, ContentPost, Decision, PostFormat, PostStatus, User
from app.models.approval_decision import MAX_COMMENT_LENGTH
from app.routes.brands import _get_brand_for_member
from app.services.notifications import NotificationsDep

router = APIRouter(prefix="/posts", tags=["posts"])

# A creator may send a post for approval from these statuses.
# Rejected posts can be sent again after the creator fixes them.
SUBMITTABLE = {PostStatus.DRAFT, PostStatus.REJECTED}


class PostDetail(BaseModel):
    id: int
    brand_id: int
    title: str
    format: PostFormat
    status: PostStatus
    body_json: dict[str, Any]
    author_email: str | None
    # The comment on the latest approve / reject decision, so the creator sees what to fix.
    last_review_comment: str | None
    created_at: datetime
    updated_at: datetime


class ApproveRequest(BaseModel):
    comment: str | None = Field(default=None, max_length=MAX_COMMENT_LENGTH)

    @field_validator("comment")
    @classmethod
    def blank_is_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class RejectRequest(BaseModel):
    comment: str = Field(max_length=MAX_COMMENT_LENGTH)

    @field_validator("comment")
    @classmethod
    def comment_required(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A comment is required when rejecting a post.")
        return value


def _get_post_for_member(post_id: int, user: User, session: SessionDep) -> ContentPost:
    """The post, if the user may see its brand. Else 404/403."""
    post = session.get(ContentPost, post_id)
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Post not found.")
    _get_brand_for_member(post.brand_id, user, session)
    return post


def _post_detail(post: ContentPost, session: SessionDep) -> PostDetail:
    author = session.get(User, post.author_id) if post.author_id else None
    latest = session.exec(
        select(ApprovalDecision)
        .where(ApprovalDecision.post_id == post.id)
        .order_by(ApprovalDecision.id.desc())
    ).first()
    return PostDetail(
        id=post.id,
        brand_id=post.brand_id,
        title=post.title,
        format=post.format,
        status=post.status,
        body_json=post.body_json,
        author_email=author.email if author else None,
        last_review_comment=latest.comment if latest else None,
        created_at=post.created_at,
        updated_at=post.updated_at,
    )


@router.get("/{post_id}")
def get_post(post_id: int, user: CurrentUser, session: SessionDep) -> PostDetail:
    """One post, for anyone on its brand. Media attachments come later (no media model yet)."""
    return _post_detail(_get_post_for_member(post_id, user, session), session)


@router.post("/{post_id}/submit")
def submit_post(
    post_id: int, user: CurrentUser, session: SessionDep, notifications: NotificationsDep
) -> PostDetail:
    """The post's author sends it to the brand owner for approval: draft/rejected -> pending."""
    post = _get_post_for_member(post_id, user, session)
    if post.author_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Only the post's author can submit it.")
    if post.status not in SUBMITTABLE:
        # 409: the user may submit, but not while the post is in this status.
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail=f"A {post.status} post cannot be submitted."
        )

    post.status = PostStatus.PENDING
    session.add(post)
    session.commit()
    session.refresh(post)

    brand = session.get(Brand, post.brand_id)
    notifications.post_submitted(post, session.get(User, brand.owner_user_id))
    return _post_detail(post, session)


def _review(
    post_id: int, user: User, session: SessionDep, decision: Decision, comment: str | None
) -> PostDetail:
    """Save the brand owner's decision and set the post's status to match, in one commit."""
    post = session.get(ContentPost, post_id)
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Post not found.")
    brand = session.get(Brand, post.brand_id)
    # Only the real owner: an admin can read posts but not decide on a brand's content.
    if brand.owner_user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Only the brand owner can review posts.")
    if post.status != PostStatus.PENDING:
        raise HTTPException(
            status.HTTP_409_CONFLICT, detail=f"A {post.status} post cannot be reviewed."
        )

    session.add(
        ApprovalDecision(post_id=post.id, reviewer_id=user.id, decision=decision, comment=comment)
    )
    post.status = PostStatus.APPROVED if decision == Decision.APPROVED else PostStatus.REJECTED
    session.add(post)
    session.commit()
    session.refresh(post)
    return _post_detail(post, session)


@router.post("/{post_id}/approve")
def approve_post(
    post_id: int, user: CurrentUser, session: SessionDep, body: ApproveRequest | None = None
) -> PostDetail:
    """The brand owner approves a pending post. The body (an optional comment) can be left out."""
    comment = body.comment if body else None
    return _review(post_id, user, session, Decision.APPROVED, comment)


@router.post("/{post_id}/reject")
def reject_post(post_id: int, body: RejectRequest, user: CurrentUser, session: SessionDep) -> PostDetail:
    """The brand owner rejects a pending post. A comment saying what to fix is required."""
    return _review(post_id, user, session, Decision.REJECTED, body.comment)
