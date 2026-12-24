"""UserBrandMembership table: which brands a creator works for (#24, #106).

The user's role (owner / creator / admin) stays on the users table. The brand
owner is `brands.owner_user_id`; this table is for the other people on a brand.

A user can belong to many brands (#106 removed the v1 "one brand per creator"
limit). Only the (user_id, brand_id) pair is unique. The active brand lives in
the login token, not here: POST /brands/{id}/switch issues a token with
`brand_id`, and GET /auth/me returns it as `active_brand_id`. The user_id and
brand_id indexes cover both lookups ("my brands" and "this brand's team"), so
#106 needed no migration.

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
