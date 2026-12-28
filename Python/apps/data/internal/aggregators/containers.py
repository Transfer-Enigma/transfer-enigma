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
    size, _requested_type = parse_container_designation(container_type)
    candidates = [
        c
        for c in containers
        if c.size == size
        and c.weight_from <= weight <= c.weight_to
    ]

    # Every same-size type is a candidate; the weight-bucket rule applies inside each type group.
    candidates_by_type: dict[str, list] = {}
    for container in candidates:
        candidates_by_type.setdefault(_container_type(container), []).append(container)

    pool = []
    for group in candidates_by_type.values():
        if len(group) <= 1:
            pool.extend(group)
            continue
        closing = [c for c in group if c.weight_to == weight]
        opening = [c for c in group if c.weight_from == weight]
        if closing and opening:
            interior = [c for c in group if c.weight_from < weight < c.weight_to]
            pool.extend(closing + interior)
        else:
            pool.extend(group)
    return [c.id for c in pool]
