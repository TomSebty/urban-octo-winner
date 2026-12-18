"""Post routes: read one post (#116)."""

from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.core.auth import CurrentUser
from app.db import SessionDep
from app.models import ContentPost, PostFormat, PostStatus, User
from app.routes.brands import _get_brand_for_member

router = APIRouter(prefix="/posts", tags=["posts"])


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


@router.get("/{post_id}")
def get_post(post_id: int, user: CurrentUser, session: SessionDep) -> PostDetail:
    """One post, for anyone on its brand. Media attachments come later (no media model yet)."""
    post = session.get(ContentPost, post_id)
    if post is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Post not found.")
    _get_brand_for_member(post.brand_id, user, session)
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
