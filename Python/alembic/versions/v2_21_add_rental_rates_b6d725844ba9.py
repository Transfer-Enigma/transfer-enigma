"""v2_21_add_rental_rates

Revision ID: b6d725844ba9
Revises: 40369a783726
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'b6d725844ba9'
down_revision: Union[str, Sequence[str], None] = '40369a783726'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the rental_rates table for SOC container rental."""
    op.create_table('rental_rates',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('pickup_point_id', sa.Integer(), nullable=False),
    sa.Column('return_point_id', sa.Integer(), nullable=False),
    sa.Column('container_id', sa.Integer(), nullable=False),
    sa.Column('price', sa.Float(), nullable=True),
    sa.Column('currency', sa.String(length=10), nullable=True),
    sa.Column('conversation_percents', sa.Float(), nullable=True),
    sa.Column('deposit_value', sa.Float(), nullable=True),
    sa.Column('deposit_currency', sa.String(length=10), nullable=True),
    sa.Column('free_days', sa.Integer(), nullable=True),
    sa.Column('daily_rate', sa.Float(), nullable=True),
    sa.Column('daily_currency', sa.String(length=10), nullable=True),
    sa.Column('effective_from', sa.DateTime(timezone=False), nullable=False),
    sa.Column('effective_to', sa.DateTime(timezone=False), nullable=False),
    sa.ForeignKeyConstraint(['container_id'], ['containers.id'], name='fk__rental_rate_container'),
    sa.ForeignKeyConstraint(['pickup_point_id'], ['points.id'], name='fk__rental_rate_pickup', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['return_point_id'], ['points.id'], name='fk__rental_rate_return', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('pickup_point_id', 'return_point_id', 'container_id', 'effective_from', 'effective_to', name='uk__rental_rate_match')
    )


def downgrade() -> None:
    """Drop the rental_rates table."""
    op.drop_table('rental_rates')
