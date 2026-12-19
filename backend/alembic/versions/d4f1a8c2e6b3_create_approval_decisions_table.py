"""create approval_decisions table

Revision ID: d4f1a8c2e6b3
Revises: be5dec9f4548
Create Date: 2026-12-19 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # SQLModel string columns use sqlmodel.sql.sqltypes.AutoString


# revision identifiers, used by Alembic.
revision: str = 'd4f1a8c2e6b3'
down_revision: Union[str, Sequence[str], None] = 'be5dec9f4548'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('approval_decisions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('post_id', sa.Integer(), nullable=False),
    sa.Column('reviewer_id', sa.Integer(), nullable=True),
    sa.Column('decision', sa.Enum('approved', 'rejected', name='approval_decision'), nullable=False),
    sa.Column('comment', sqlmodel.sql.sqltypes.AutoString(length=1000), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['post_id'], ['content_posts.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['reviewer_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_approval_decisions_post_id'), 'approval_decisions', ['post_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_approval_decisions_post_id'), table_name='approval_decisions')
    op.drop_table('approval_decisions')
    # Postgres keeps enum types after the table is gone; drop it so upgrade can recreate it.
    sa.Enum(name='approval_decision').drop(op.get_bind(), checkfirst=True)
