"""v2_19_add_alternative_ports

Revision ID: 82117e6188cd
Revises: f2c6f529f4f0
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '82117e6188cd'
down_revision: Union[str, Sequence[str], None] = 'f2c6f529f4f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the alternative_ports table."""
    op.create_table('alternative_ports',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('point_id', sa.Integer(), nullable=False),
    sa.Column('alternative_point_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['alternative_point_id'], ['points.id'], name='fk__alternative_port_alternative', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['point_id'], ['points.id'], name='fk__alternative_port_point', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('point_id', 'alternative_point_id', name='uk__alternative_port_pair')
    )


def downgrade() -> None:
    """Drop the alternative_ports table."""
    op.drop_table('alternative_ports')
