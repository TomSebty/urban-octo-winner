"""add content_posts.scheduled_for

Revision ID: f3c7e1a9b2d4
Revises: e8b2c4d6f1a3
Create Date: 2027-01-01 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3c7e1a9b2d4'
down_revision: Union[str, Sequence[str], None] = 'e8b2c4d6f1a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Nullable, so existing posts simply start as "not scheduled".
    op.add_column('content_posts', sa.Column('scheduled_for', sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f('ix_content_posts_scheduled_for'), 'content_posts', ['scheduled_for'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_content_posts_scheduled_for'), table_name='content_posts')
    op.drop_column('content_posts', 'scheduled_for')
