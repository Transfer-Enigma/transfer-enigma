"""v2_17_add_job_logs

Revision ID: 12cedb9bdd20
Revises: 9f94eed1c992
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '12cedb9bdd20'
down_revision: Union[str, Sequence[str], None] = '9f94eed1c992'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the job_logs table for scheduler run tracking."""
    op.create_table('job_logs',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('job_name', sa.String(length=100), nullable=False),
    sa.Column('status', sa.String(length=20), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=False), nullable=False),
    sa.Column('finished_at', sa.DateTime(timezone=False), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_job_logs_job_name'), 'job_logs', ['job_name'], unique=False)


def downgrade() -> None:
    """Drop the job_logs table."""
    op.drop_index(op.f('ix_job_logs_job_name'), table_name='job_logs')
    op.drop_table('job_logs')
