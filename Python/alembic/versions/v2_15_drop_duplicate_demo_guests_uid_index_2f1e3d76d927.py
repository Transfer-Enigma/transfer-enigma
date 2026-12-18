"""v2_15_drop_duplicate_demo_guests_uid_index

Revision ID: 2f1e3d76d927
Revises: 2e82664000d8
Create Date: 2026-12-18 04:48:05.947287

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '2f1e3d76d927'
down_revision: Union[str, Sequence[str], None] = '2e82664000d8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Drop the redundant unnamed unique index on demo_guests.uid.

    v2_08 created both an unnamed UniqueConstraint (index 'uid') and a
    unique index 'ix_demo_guests_uid' on the same column. Keep the named
    index, which the ORM model declares as a unique Index.
    """
    op.drop_index(op.f('uid'), table_name='demo_guests')


def downgrade() -> None:
    """Restore the unnamed unique index on demo_guests.uid."""
    op.create_index(op.f('uid'), 'demo_guests', ['uid'], unique=True)
