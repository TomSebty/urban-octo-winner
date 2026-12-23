"""PostEmbedding table (#43): the vector for one past post, used by RAG retrieval."""

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Column, ForeignKey, Integer
from sqlmodel import Field, SQLModel

# gemini-embedding-001 cut down to 768 dims (see app/services/embedding_service.py).
EMBEDDING_DIM = 768


class PostEmbedding(SQLModel, table=True):
    __tablename__ = "post_embeddings"

    # One vector per past post; deleting the post (or its brand) deletes the vector.
    past_post_id: int = Field(
        sa_column=Column(Integer, ForeignKey("past_posts.id", ondelete="CASCADE"), primary_key=True)
    )
    # pgvector on Postgres; plain JSON list on SQLite so unit tests run without Postgres.
    embedding: list[float] = Field(
        sa_column=Column(Vector(EMBEDDING_DIM).with_variant(JSON(), "sqlite"), nullable=False)
    )
