"""v2_14_points_synonyms

Revision ID: 2e82664000d8
Revises: 87818767c666
Create Date: 2026-12-10 01:44:19.224839

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '2e82664000d8'
down_revision: Union[str, Sequence[str], None] = '87818767c666'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('point_synonyms',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('lang', sa.Enum('RU', 'EN', name='point_synonym_lang'), nullable=False),
        sa.Column('origin', sa.String(length=100), nullable=False),
        sa.Column('synonyms', sa.Text(), nullable=False),
        sa.Column(
            'apply_mode',
            sa.Enum('LOAD', 'SEARCH', 'SEARCH_MERGE', name='pointsynonymapplymode'),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('lang', 'origin', 'apply_mode', name='uk__point_synonym_lang_origin_mode')
    )
    op.create_index('ix_point_synonym_apply_mode', 'point_synonyms', ['apply_mode'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_point_synonym_apply_mode', table_name='point_synonyms')
    op.drop_table('point_synonyms')
