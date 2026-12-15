"""BannedWord table: a word or phrase a brand never wants in its posts."""

from typing import TYPE_CHECKING

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel

if TYPE_CHECKING:
    from app.models.brand import Brand


class BannedWord(SQLModel, table=True):
    __tablename__ = "banned_words"
    # The same word can't be listed twice for one brand.
    __table_args__ = (UniqueConstraint("brand_id", "word"),)

    id: int | None = Field(default=None, primary_key=True)
    # Deleting a brand deletes its banned words too.
    brand_id: int = Field(foreign_key="brands.id", ondelete="CASCADE", index=True)
    word: str = Field(max_length=100)

    brand: "Brand" = Relationship(back_populates="banned_words")
