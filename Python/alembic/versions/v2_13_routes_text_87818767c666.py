"""v2_13_routes_text

Revision ID: 87818767c666
Revises: c4c8e1f70a2b
Create Date: 2026-12-09 01:43:38.174452

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = '87818767c666'
down_revision: Union[str, Sequence[str], None] = 'c4c8e1f70a2b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Widen routes.comment and routes.timetable to TEXT."""
    op.alter_column('routes', 'comment',
               existing_type=mysql.VARCHAR(length=255),
               type_=sa.Text(),
               existing_nullable=True)
    op.alter_column('routes', 'timetable',
               existing_type=mysql.VARCHAR(length=255),
               type_=sa.Text(),
               existing_nullable=True)


def downgrade() -> None:
    """Shrink the two columns back to VARCHAR(255)."""
    op.alter_column('routes', 'timetable',
               existing_type=sa.Text(),
               type_=mysql.VARCHAR(length=255),
               existing_nullable=True)
    op.alter_column('routes', 'comment',
               existing_type=sa.Text(),
               type_=mysql.VARCHAR(length=255),
               existing_nullable=True)
