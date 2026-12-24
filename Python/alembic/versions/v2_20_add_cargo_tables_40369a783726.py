"""v2_20_add_cargo_tables

Revision ID: 40369a783726
Revises: 82117e6188cd
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '40369a783726'
down_revision: Union[str, Sequence[str], None] = '82117e6188cd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create cargo reference tables: sanctions, guards, code mappings."""
    op.create_table('cargo_sanctions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=20), nullable=False),
    sa.Column('sanctioned', sa.Boolean(), nullable=False),
    sa.Column('price_threshold', sa.Float(), nullable=True),
    sa.Column('threshold_currency', sa.String(length=10), nullable=True),
    sa.Column('description', sa.String(length=255), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code', name='uk__cargo_sanction_code')
    )
    op.create_index(op.f('ix_cargo_sanctions_code'), 'cargo_sanctions', ['code'], unique=False)
    op.create_table('cargo_guards',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=20), nullable=False),
    sa.Column('guard_required', sa.Boolean(), nullable=False),
    sa.Column('description', sa.String(length=255), nullable=True),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code', name='uk__cargo_guard_code')
    )
    op.create_index(op.f('ix_cargo_guards_code'), 'cargo_guards', ['code'], unique=False)
    op.create_table('cargo_code_mappings',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=20), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('code', name='uk__cargo_code_mapping_code')
    )
    op.create_index(op.f('ix_cargo_code_mappings_code'), 'cargo_code_mappings', ['code'], unique=False)


def downgrade() -> None:
    """Drop cargo reference tables."""
    op.drop_index(op.f('ix_cargo_code_mappings_code'), table_name='cargo_code_mappings')
    op.drop_table('cargo_code_mappings')
    op.drop_index(op.f('ix_cargo_guards_code'), table_name='cargo_guards')
    op.drop_table('cargo_guards')
    op.drop_index(op.f('ix_cargo_sanctions_code'), table_name='cargo_sanctions')
    op.drop_table('cargo_sanctions')
