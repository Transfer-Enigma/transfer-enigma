from dataclasses import dataclass

from shared.orm.container import ContainerModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class ContainerCatalogEntry:
    size: int
    type: str  # noqa: A003
    designation: str
    max_weight: float


async def fetch_containers(db_session: AsyncSession) -> list[ContainerCatalogEntry]:
    stmt = (
        select(
            ContainerModel.size,
            ContainerModel.type,
            func.max(ContainerModel.weight_to),
        )
        .group_by(ContainerModel.size, ContainerModel.type)
        .order_by(ContainerModel.size, ContainerModel.type)
    )
    rows = (await db_session.execute(stmt)).all()
    return [
        ContainerCatalogEntry(
            size=size,
            type=str(container_type).strip().upper(),
            designation=f"{size}{str(container_type).strip().upper()}",
            max_weight=float(max_weight),
        )
        for size, container_type, max_weight in rows
    ]
