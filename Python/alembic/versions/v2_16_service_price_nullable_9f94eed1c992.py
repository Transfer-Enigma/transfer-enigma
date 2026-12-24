"""v2_16_service_price_nullable

Revision ID: 9f94eed1c992
Revises: 2f1e3d76d927
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '9f94eed1c992'
down_revision: Union[str, Sequence[str], None] = '2f1e3d76d927'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Make service price and currency nullable so unknown prices load."""
    op.alter_column('service_prices', 'currency', existing_type=sa.String(length=10), nullable=True)
    op.alter_column('service_prices', 'price', existing_type=sa.Float(), nullable=True)


def downgrade() -> None:
    """Restore non-nullable service price and currency."""
    # Rows loaded with an unknown price after the upgrade cannot satisfy NOT NULL, so drop them.
    op.execute("DELETE FROM service_prices WHERE price IS NULL OR currency IS NULL")
    op.alter_column('service_prices', 'price', existing_type=sa.Float(), nullable=False)
    op.alter_column('service_prices', 'currency', existing_type=sa.String(length=10), nullable=False)
