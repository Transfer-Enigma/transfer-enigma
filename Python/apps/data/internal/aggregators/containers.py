import datetime

from shared.database import get_database
from shared.orm.container import ContainerModel
from sqlalchemy import select

from .transformers.containers import transform_containers


async def get_containers(date: datetime.date, departure_id: str, destination_id: str):
    async with get_database().session_context() as session:
        res = await session.execute(
            select(ContainerModel).order_by(ContainerModel.size)
        )
    orm_containers = res.scalars().all()
    return transform_containers(orm_containers)


def search_container_ids(containers: list, weight: int, size: int):
    candidates = [
        c
        for c in containers
        if c.size == size
        and c.weight_from <= weight <= c.weight_to
    ]
    if len(candidates) <= 1:
        return [c.id for c in candidates]

    closing = [c for c in candidates if c.weight_to == weight]
    opening = [c for c in candidates if c.weight_from == weight]
    if closing and opening:
        interior = [c for c in candidates if c.weight_from < weight < c.weight_to]
        return [c.id for c in closing + interior]
    return [c.id for c in candidates]
