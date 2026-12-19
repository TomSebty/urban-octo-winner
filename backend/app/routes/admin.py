"""Admin routes: system admins manage all users (#92, #93)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlmodel import col, func, select

from app.core.auth import require_roles
from app.db import SessionDep
from app.models import User
from app.schemas.admin import AdminUserOut, AdminUserPage
from app.schemas.auth import Role

# Every route in this router requires an admin, including ones added later.
router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_roles([Role.ADMIN]))],
)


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
        items=[AdminUserOut(id=u.id, email=u.email, role=u.role) for u in users],
        total=total,
        limit=limit,
        offset=offset,
    )
