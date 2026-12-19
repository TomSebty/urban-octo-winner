"""Response shapes for the admin routes (#92)."""

from pydantic import BaseModel

from app.schemas.auth import Role


class AdminUserOut(BaseModel):
    """One user as an admin sees them. Never includes the password hash."""

    id: int
    email: str
    role: Role


class AdminUserPage(BaseModel):
    """One page of users, plus the total so the UI can show page numbers."""

    items: list[AdminUserOut]
    total: int
    limit: int
    offset: int
