"""User table: login identity and RBAC role."""

from sqlalchemy import Column
from sqlalchemy import Enum as SAEnum
from sqlmodel import Field, SQLModel

from app.schemas.auth import Role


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
