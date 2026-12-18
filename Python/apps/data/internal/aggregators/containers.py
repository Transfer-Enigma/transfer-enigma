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


def search_container_ids(containers: list, weight: int, container_type: str):
    size = int(container_type[:2])
    requested_type = container_type[2:]
    candidates = [
        c
        for c in containers
        if c.size == size
        and c.weight_from <= weight <= c.weight_to
    ]

    exact = [c for c in candidates if c.type == requested_type]
    pool = exact or ([c for c in candidates if c.type == "HC"] if container_type == "40DC" else [])
    if len(pool) <= 1:
        return [c.id for c in pool]

    closing = [c for c in pool if c.weight_to == weight]
    selected = closing or pool
    return [min(selected, key=lambda c: (c.weight_to - c.weight_from, c.id)).id]
