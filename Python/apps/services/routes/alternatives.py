from collections import defaultdict

from shared.database import get_database
from shared.orm.alternative_port import AlternativePortModel
from sqlalchemy import select


async def fetch_alternative_map(point_ids: list[int]) -> dict[int, list[int]]:
    if not point_ids:
        return {}

    async with get_database().session_context() as session:
        rows = (
            await session.execute(
                select(AlternativePortModel)
                .where(AlternativePortModel.point_id.in_(point_ids))
                .order_by(AlternativePortModel.id)
            )
        ).scalars().all()

    alternatives: dict[int, list[int]] = defaultdict(list)
    for row in rows:
        alternatives[row.point_id].append(row.alternative_point_id)
    return dict(alternatives)
