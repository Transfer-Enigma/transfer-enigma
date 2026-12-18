"""v2_18_service_price_vat

Revision ID: f2c6f529f4f0
Revises: 12cedb9bdd20
Create Date: 2026-12-18

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'f2c6f529f4f0'
down_revision: Union[str, Sequence[str], None] = '12cedb9bdd20'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add nullable VAT flag to service prices."""
    op.add_column('service_prices', sa.Column('vat_included', sa.Boolean(), nullable=True))


def downgrade() -> None:
    """Drop the VAT flag from service prices."""
    op.drop_column('service_prices', 'vat_included')
