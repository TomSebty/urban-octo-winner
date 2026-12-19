"""Admin routes: system admins manage all users (#92, #93)."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session, col, func, select

from app.core.auth import require_roles
from app.db import SessionDep
from app.models import User
from app.schemas.admin import AdminUserOut, AdminUserPage
from app.schemas.auth import Role

logger = logging.getLogger(__name__)

# Defined once, so FastAPI runs the check once per request even when a route
# also asks for the admin user.
require_admin = require_roles([Role.ADMIN])
AdminUser = Annotated[User, Depends(require_admin)]

# Every route in this router requires an admin, including ones added later.
router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
)


def _to_out(user: User) -> AdminUserOut:
    return AdminUserOut(
        id=user.id, email=user.email, role=user.role, is_blocked=user.is_blocked
    )


def _get_user_or_404(session: Session, user_id: int) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="User not found.")
    return user


def _set_blocked(session: Session, user: User, blocked: bool) -> None:
    # Saving the same value again is harmless, so a double click is fine.
    user.is_blocked = blocked
    session.add(user)
    session.commit()
    session.refresh(user)


@router.get("/users")
def list_users(
    session: SessionDep,
    search: Annotated[
        str | None, Query(max_length=254, description="Part of an email address.")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdminUserPage:
    """List all users, oldest first, optionally filtered by email."""
    query = select(User)
    if search and search.strip():
        # Emails are stored lowercase; autoescape treats % and _ as plain text.
        term = search.strip().lower()
        query = query.where(col(User.email).contains(term, autoescape=True))

    total = session.exec(select(func.count()).select_from(query.subquery())).one()
    users = session.exec(query.order_by(User.id).offset(offset).limit(limit)).all()
    return AdminUserPage(
        items=[_to_out(user) for user in users],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/users/{user_id}/block")
def block_user(user_id: int, admin: AdminUser, session: SessionDep) -> AdminUserOut:
    """Block a user: they can't log in, and their tokens stop working."""
    user = _get_user_or_404(session, user_id)
    if user.id == admin.id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="You can't block your own account."
        )
    _set_blocked(session, user, True)
    # Audit log: ids only, to keep personal details out of the logs.
    logger.info("Admin %s blocked user %s", admin.id, user.id)
    return _to_out(user)


@router.post("/users/{user_id}/unblock")
def unblock_user(user_id: int, admin: AdminUser, session: SessionDep) -> AdminUserOut:
    """Let a blocked user log in again."""
    user = _get_user_or_404(session, user_id)
    _set_blocked(session, user, False)
    logger.info("Admin %s unblocked user %s", admin.id, user.id)
    return _to_out(user)
