"""Post routes: read one post (#116), submit it for approval (#86), approve / reject it (#87),
AI edit (#77), the image generation stub (#113) and scheduling (#185)."""

import os
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlmodel import select

from app.ai.edit import QUICK_ACTIONS, edit_post
from app.core.auth import CurrentUser
from app.core.dates import as_utc
from app.db import SessionDep
from app.models import (
    ApprovalDecision,
    Brand,
    ContentPost,
    Decision,
    PostFormat,
    PostStatus,
    User,
)
from app.models.approval_decision import MAX_COMMENT_LENGTH
from app.routes.brands import _brand_info, _get_brand_for_member
from app.schemas.post_formats import post_title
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
    # The planned publish time (#185), or None when not scheduled.
    scheduled_for: datetime | None
    created_at: datetime
    updated_at: datetime

    @field_validator("scheduled_for")
    @classmethod
    def scheduled_in_utc(cls, value: datetime | None) -> datetime | None:
        return as_utc(value)


class ScheduleRequest(BaseModel):
    # Required key: a date sets the schedule, null clears it.
    scheduled_for: datetime | None

    @field_validator("scheduled_for")
    @classmethod
    def future_with_timezone(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("scheduled_for must include a timezone, e.g. 2027-01-15T10:00:00+02:00.")
        value = value.astimezone(timezone.utc)  # store every time in UTC
        if value <= datetime.now(timezone.utc):
            raise ValueError("scheduled_for must be in the future.")
        return value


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
        scheduled_for=post.scheduled_for,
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


class EditAction(StrEnum):
    SHORTER = "shorter"
    MORE_FORMAL = "more_formal"
    MORE_CASUAL = "more_casual"
    ADD_EMOJIS = "add_emojis"
    CUSTOM = "custom"


class EditAIRequest(BaseModel):
    action: EditAction
    custom_prompt: str | None = Field(default=None, max_length=500, description="Required when action is custom")


@router.post("/{post_id}/edit-ai")
def edit_post_with_ai(post_id: int, body: EditAIRequest, user: CurrentUser, session: SessionDep) -> PostDetail:
    """Rewrite a draft with a quick action (shorter, more formal...) or a custom instruction (#77).

    The post's author or the brand owner, on a draft or rejected post. Overwrites the draft.
    """
    post = _get_post_for_member(post_id, user, session)
    brand = session.get(Brand, post.brand_id)
    if user.id not in (post.author_id, brand.owner_user_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Only the author or the brand owner can edit this post.")
    if post.status not in SUBMITTABLE:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=f"A {post.status} post cannot be edited.")
    if body.action == EditAction.CUSTOM:
        instruction = (body.custom_prompt or "").strip()
        if not instruction:
            raise HTTPException(422, detail="custom_prompt is required for a custom edit.")
    else:
        instruction = QUICK_ACTIONS[body.action.value]

    try:
        new_body = edit_post(post.body_json, post.format.value, instruction, _brand_info(brand))
    except TimeoutError:
        raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, detail="The AI did not answer in time. Try again.")
    post.body_json = new_body
    post.title = post_title(new_body)
    session.add(post)
    session.commit()
    session.refresh(post)
    return _post_detail(post, session)


class GeneratedImage(BaseModel):
    image_url: str
    prompt: str


@router.post(
    "/{post_id}/generate-image",
    responses={501: {"description": "Image generation is turned off (IMAGE_GENERATION_ENABLED is not true)."}},
)
def generate_image(post_id: int, user: CurrentUser, session: SessionDep) -> GeneratedImage:
    """Stub (#113): a placeholder image for an image post's image_prompt.

    Off by default; set IMAGE_GENERATION_ENABLED=true to get a mock URL. A real image model plugs in here later.
    """
    post = _get_post_for_member(post_id, user, session)
    if post.format != PostFormat.IMAGE:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Only image posts can generate an image.")
    if os.getenv("IMAGE_GENERATION_ENABLED", "false").lower() != "true":
        raise HTTPException(status.HTTP_501_NOT_IMPLEMENTED, detail="Image generation is not available yet.")
    prompt = str(post.body_json.get("image_prompt") or post.title)
    return GeneratedImage(image_url=f"https://placehold.co/1080x1080?text={quote(prompt[:60])}", prompt=prompt)


@router.put("/{post_id}/schedule")
def schedule_post(post_id: int, body: ScheduleRequest, user: CurrentUser, session: SessionDep) -> PostDetail:
    """The brand owner sets (or, with null, clears) when an approved post will be published (#185).

    An approved post never goes back to draft today (AI edit is for drafts and rejected posts only),
    so a schedule cannot outlive its approval. If that ever changes, clear scheduled_for there.
    """
    post = session.get(ContentPost, post_id)
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Post not found.")
    brand = session.get(Brand, post.brand_id)
    # Only the real owner, like approve / reject: everyone else on the brand can only see the date.
    if brand.owner_user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Only the brand owner can schedule posts.")
    if post.status != PostStatus.APPROVED:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Only approved posts can be scheduled.")

    post.scheduled_for = body.scheduled_for
    session.add(post)
    session.commit()
    session.refresh(post)
    return _post_detail(post, session)
