"""v2_22_add_vk_bot_users

Revision ID: 31862265fbc6
Revises: b6d725844ba9
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '31862265fbc6'
down_revision: Union[str, Sequence[str], None] = 'b6d725844ba9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the vk_bot_users table for per-user letter profits."""
    op.create_table('vk_bot_users',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('vk_user_id', sa.BigInteger(), nullable=False),
    sa.Column('sea_profit', sa.Float(), nullable=True),
    sa.Column('sea_profit_currency', sa.String(length=10), nullable=True),
    sa.Column('rail_profit', sa.Float(), nullable=True),
    sa.Column('rail_profit_currency', sa.String(length=10), nullable=True),
    sa.Column('drop_profit', sa.Float(), nullable=True),
    sa.Column('drop_profit_currency', sa.String(length=10), nullable=True),
    sa.Column('truck_profit', sa.Float(), nullable=True),
    sa.Column('truck_profit_currency', sa.String(length=10), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=False), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=False), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('vk_user_id', name='uk__vk_bot_user')
    )
    op.create_index(op.f('ix_vk_bot_users_vk_user_id'), 'vk_bot_users', ['vk_user_id'], unique=False)


def downgrade() -> None:
    """Drop the vk_bot_users table."""
    op.drop_index(op.f('ix_vk_bot_users_vk_user_id'), table_name='vk_bot_users')
    op.drop_table('vk_bot_users')
