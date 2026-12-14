"""User table: login identity and RBAC role."""

from typing import TYPE_CHECKING

from sqlalchemy import Column
from sqlalchemy import Enum as SAEnum
from sqlmodel import Field, Relationship, SQLModel

from app.schemas.auth import Role

if TYPE_CHECKING:
    from app.models.brand import Brand


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(max_length=254, unique=True, index=True)
    hashed_password: str = Field(max_length=255)
    role: Role = Field(
        sa_column=Column(
            SAEnum(
                Role,
                name="user_role",
                values_callable=lambda enum: [member.value for member in enum],
            ),
            nullable=False,
        )
    )

    brands: list["Brand"] = Relationship(
        back_populates="owner",
        # Leave brands untouched when a user is deleted, so the database's
        # foreign key refuses the delete while the user still owns brands.
        sa_relationship_kwargs={"passive_deletes": "all"},
    )
