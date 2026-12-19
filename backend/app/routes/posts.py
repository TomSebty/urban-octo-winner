"""Post routes: read one post (#116), submit it for approval (#86)."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.core.auth import CurrentUser
from app.db import SessionDep
from app.models import Brand, ContentPost, PostFormat, PostStatus, User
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
    created_at: datetime
    updated_at: datetime


def _get_post_for_member(post_id: int, user: User, session: SessionDep) -> ContentPost:
    """The post, if the user may see its brand. Else 404/403."""
    post = session.get(ContentPost, post_id)
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Post not found.")
    _get_brand_for_member(post.brand_id, user, session)
    return post


def _post_detail(post: ContentPost, session: SessionDep) -> PostDetail:
    author = session.get(User, post.author_id) if post.author_id else None
    return PostDetail(
        id=post.id,
        brand_id=post.brand_id,
        title=post.title,
        format=post.format,
        status=post.status,
        body_json=post.body_json,
        author_email=author.email if author else None,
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
