"""v2_17_free_form_container_type

Revision ID: 9410e1b99246
Revises: 9f94eed1c992
Create Date: 2026-12-26

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '9410e1b99246'
down_revision: Union[str, Sequence[str], None] = '9f94eed1c992'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _merge_duplicate_containers(bind) -> None:
    rows = bind.execute(sa.text(
        "SELECT id, size, type, weight_from, weight_to FROM containers ORDER BY id"
    )).fetchall()
    kept_by_geometry: dict[tuple, int] = {}
    duplicates: list[tuple[int, int]] = []
    for row in rows:
        geometry = (row.size, str(row.type), row.weight_from, row.weight_to)
        kept_id = kept_by_geometry.get(geometry)
        if kept_id is None:
            kept_by_geometry[geometry] = row.id
        else:
            duplicates.append((row.id, kept_id))

    for duplicate_id, kept_id in duplicates:
        bind.execute(sa.text(
            "DELETE FROM prices WHERE container_id = :duplicate_id AND EXISTS "
            "(SELECT 1 FROM prices AS kept WHERE kept.container_id = :kept_id "
            "AND kept.route_id = prices.route_id)"
        ), {"duplicate_id": duplicate_id, "kept_id": kept_id})
        bind.execute(sa.text(
            "DELETE FROM service_prices WHERE container_id = :duplicate_id AND EXISTS "
            "(SELECT 1 FROM service_prices AS kept WHERE kept.container_id = :kept_id "
            "AND kept.route_id = service_prices.route_id "
            "AND kept.service_id = service_prices.service_id)"
        ), {"duplicate_id": duplicate_id, "kept_id": kept_id})
        bind.execute(sa.text(
            "DELETE FROM `drop` WHERE container_id = :duplicate_id AND EXISTS "
            "(SELECT 1 FROM `drop` AS kept WHERE kept.container_id = :kept_id "
            "AND kept.start_point_id = `drop`.start_point_id "
            "AND kept.end_point_id = `drop`.end_point_id "
            "AND kept.company_id = `drop`.company_id "
            "AND kept.effective_from = `drop`.effective_from "
            "AND kept.effective_to = `drop`.effective_to)"
        ), {"duplicate_id": duplicate_id, "kept_id": kept_id})
        for table in ("prices", "service_prices", "`drop`"):
            bind.execute(sa.text(
                f"UPDATE {table} SET container_id = :kept_id WHERE container_id = :duplicate_id"
            ), {"duplicate_id": duplicate_id, "kept_id": kept_id})
        bind.execute(sa.text(
            "DELETE FROM containers WHERE id = :duplicate_id"
        ), {"duplicate_id": duplicate_id})


def upgrade() -> None:
    """Replace the container type enum with a free-form string."""
    _merge_duplicate_containers(op.get_bind())
    op.drop_constraint('uk__fingerprint', 'containers', type_='unique')
    op.alter_column(
        'containers', 'type',
        existing_type=sa.Enum('DC', 'HC', name='containertype'),
        type=sa.String(length=6),
        nullable=False,
    )
    op.create_unique_constraint(
        'uk__containers_uid', 'containers',
        ['size', 'type', 'weight_from', 'weight_to'],
    )


def downgrade() -> None:
    """Restore the container type enum, dropping unsupported containers."""
    bind = op.get_bind()
    unsupported = bind.execute(sa.text(
        "SELECT id FROM containers WHERE type NOT IN ('DC', 'HC')"
    )).fetchall()
    for (container_id,) in unsupported:
        for table in ("service_prices", "prices", "`drop`"):
            bind.execute(sa.text(
                f"DELETE FROM {table} WHERE container_id = :container_id"
            ), {"container_id": container_id})
    bind.execute(sa.text(
        "DELETE FROM containers WHERE type NOT IN ('DC', 'HC')"
    ))
    op.drop_constraint('uk__containers_uid', 'containers', type_='unique')
    op.alter_column(
        'containers', 'type',
        existing_type=sa.String(length=6),
        type=sa.Enum('DC', 'HC', name='containertype'),
        nullable=False,
    )
    op.create_unique_constraint(
        'uk__fingerprint', 'containers',
        ['size', 'type', 'weight_from', 'weight_to', 'name'],
    )
