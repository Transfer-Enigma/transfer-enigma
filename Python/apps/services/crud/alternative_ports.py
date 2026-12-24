from fastapi import HTTPException

from entrypoints.admin.schemas.data_browser import (
    AlternativePortCreate,
    AlternativePortPatch,
    AlternativePortResponse,
    AlternativePortUpdate,
)
from services.crud.base import CRUDBase
from shared.orm.alternative_port import AlternativePortModel
from shared.orm.point import PointModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

_DUPLICATE_DETAIL = "Alternative port link already exists"


class CRUDAlternativePorts(CRUDBase):
    model = AlternativePortModel
    create_schema = AlternativePortCreate
    update_schema = AlternativePortUpdate
    patch_schema = AlternativePortPatch
    response_schema = AlternativePortResponse

    async def _validate_pair(
        self,
        session: AsyncSession,
        point_id: int,
        alternative_point_id: int,
        exclude_id: int | None = None,
    ) -> None:
        if point_id == alternative_point_id:
            raise HTTPException(status_code=422, detail="A point cannot be an alternative to itself")

        existing_points = (
            await session.execute(select(PointModel.id).where(PointModel.id.in_([point_id, alternative_point_id])))
        ).scalars().all()
        if set(existing_points) != {point_id, alternative_point_id}:
            raise HTTPException(status_code=422, detail="Both points must exist")

        stmt = select(AlternativePortModel.id).where(
            AlternativePortModel.point_id == point_id,
            AlternativePortModel.alternative_point_id == alternative_point_id,
        )
        if exclude_id is not None:
            stmt = stmt.where(AlternativePortModel.id != exclude_id)
        if (await session.execute(stmt)).scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail=_DUPLICATE_DETAIL)

    async def create(self, session: AsyncSession, data: AlternativePortCreate) -> AlternativePortResponse:
        await self._validate_pair(session, data.point_id, data.alternative_point_id)
        return await super().create(session, data)  # type: ignore[return-value]

    async def update(
        self, session: AsyncSession, id: int, data: AlternativePortUpdate  # noqa: A002
    ) -> AlternativePortResponse:
        await self._validate_pair(session, data.point_id, data.alternative_point_id, exclude_id=id)
        return await super().update(session, id, data)  # type: ignore[return-value]

    async def patch(
        self, session: AsyncSession, id: int, data: AlternativePortPatch  # noqa: A002
    ) -> AlternativePortResponse:
        current = await self._get_or_404(session, id)
        await self._validate_pair(
            session,
            data.point_id if data.point_id is not None else current.point_id,
            data.alternative_point_id if data.alternative_point_id is not None else current.alternative_point_id,
            exclude_id=id,
        )
        return await super().patch(session, id, data)  # type: ignore[return-value]


crud_alternative_ports = CRUDAlternativePorts()
