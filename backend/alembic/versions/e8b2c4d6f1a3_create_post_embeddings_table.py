"""create post_embeddings table (pgvector)

Revision ID: e8b2c4d6f1a3
Revises: d4f1a8c2e6b3
Create Date: 2026-12-23 23:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector


# revision identifiers, used by Alembic.
revision: str = 'e8b2c4d6f1a3'
down_revision: Union[str, Sequence[str], None] = 'd4f1a8c2e6b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table('post_embeddings',
    sa.Column('past_post_id', sa.Integer(), nullable=False),
    sa.Column('embedding', Vector(768), nullable=False),
    sa.ForeignKeyConstraint(['past_post_id'], ['past_posts.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('past_post_id')
    )
    # HNSW (not IVFFlat): needs no training data, so it works on an empty table
    # and stays accurate as brands upload more posts. vector_cosine_ops matches
    # the <=> (cosine distance) operator used by retrieve_top_k.
    op.execute(
        "CREATE INDEX ix_post_embeddings_embedding_hnsw ON post_embeddings "
        "USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_post_embeddings_embedding_hnsw', table_name='post_embeddings')
    op.drop_table('post_embeddings')
    # The vector extension is left installed: other database objects may use it.
