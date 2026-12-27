import datetime

from shared.database import get_database
from shared.models.container_designation import parse_container_designation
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


def _container_type(container) -> str:
    value = getattr(container.type, "value", container.type)
    return str(value).strip().upper()


def search_container_ids(containers: list, weight: int, container_type: str):
    size, requested_type = parse_container_designation(container_type)
    candidates = [
        c
        for c in containers
        if c.size == size
        and c.weight_from <= weight <= c.weight_to
    ]

    # 40DC searches both pools so HC-only routes, guard40 and drop-off survive the catalog fallback.
    allowed_types = {requested_type, "HC"} if (size, requested_type) == (40, "DC") else {requested_type}
    pool = [c for c in candidates if _container_type(c) in allowed_types]
    if len(pool) <= 1:
        return [c.id for c in pool]

    closing = [c for c in pool if c.weight_to == weight]
    opening = [c for c in pool if c.weight_from == weight]
    if closing and opening:
        interior = [c for c in pool if c.weight_from < weight < c.weight_to]
        return [c.id for c in closing + interior]
    return [c.id for c in pool]
