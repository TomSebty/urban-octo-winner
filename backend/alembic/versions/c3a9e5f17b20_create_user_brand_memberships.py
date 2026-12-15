"""create user_brand_memberships table

Revision ID: c3a9e5f17b20
Revises: b7e41c0d2a95
Create Date: 2026-12-15 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'c3a9e5f17b20'
down_revision: Union[str, Sequence[str], None] = 'b7e41c0d2a95'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('user_brand_memberships',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('user_id', sa.Integer(), nullable=False),
    sa.Column('brand_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['brand_id'], ['brands.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'brand_id')
    )
    op.create_index(op.f('ix_user_brand_memberships_brand_id'), 'user_brand_memberships', ['brand_id'], unique=False)
    op.create_index(op.f('ix_user_brand_memberships_user_id'), 'user_brand_memberships', ['user_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_user_brand_memberships_user_id'), table_name='user_brand_memberships')
    op.drop_index(op.f('ix_user_brand_memberships_brand_id'), table_name='user_brand_memberships')
    op.drop_table('user_brand_memberships')
