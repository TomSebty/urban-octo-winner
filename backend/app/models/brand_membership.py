"""UserBrandMembership table: which brand a creator works for (#24).

The user's role (owner / creator / admin) stays on the users table. The brand
owner is `brands.owner_user_id`; this table is for the other people on a brand.

Example, add a creator to brand 1:

    session.add(UserBrandMembership(user_id=creator.id, brand_id=1))
    session.commit()
"""

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class UserBrandMembership(SQLModel, table=True):
    __tablename__ = "user_brand_memberships"
    __table_args__ = (UniqueConstraint("user_id", "brand_id"),)

    id: int | None = Field(default=None, primary_key=True)
    # Deleting the user or the brand removes the membership.
    user_id: int = Field(foreign_key="users.id", ondelete="CASCADE", index=True)
    brand_id: int = Field(foreign_key="brands.id", ondelete="CASCADE", index=True)
