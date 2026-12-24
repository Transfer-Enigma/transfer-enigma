import datetime

from fastapi import HTTPException

from entrypoints.admin.schemas.data_browser import (
    RentalRateCreate,
    RentalRatePatch,
    RentalRateResponse,
    RentalRateUpdate,
)
from services.crud.base import CRUDBase
from shared.orm.container import ContainerModel
from shared.orm.point import PointModel
from shared.orm.rental import RentalRateModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


class CRUDRentalRates(CRUDBase):
    model = RentalRateModel
    create_schema = RentalRateCreate
    update_schema = RentalRateUpdate
    patch_schema = RentalRatePatch
    response_schema = RentalRateResponse

    async def _validate(
        self,
        session: AsyncSession,
        pickup_point_id: int,
        return_point_id: int,
        container_id: int,
        effective_from: datetime.date,
        effective_to: datetime.date,
        exclude_id: int | None = None,
    ) -> None:
        if effective_from > effective_to:
            raise HTTPException(status_code=422, detail="effective_from must not be after effective_to")

        point_ids = set(
            (
                await session.execute(
                    select(PointModel.id).where(PointModel.id.in_([pickup_point_id, return_point_id]))
                )
            ).scalars().all()
        )
        if point_ids != {pickup_point_id, return_point_id}:
            raise HTTPException(status_code=422, detail="Both points must exist")

        if (await session.get(ContainerModel, container_id)) is None:
            raise HTTPException(status_code=422, detail="Container must exist")

        stmt = select(RentalRateModel.id).where(
            RentalRateModel.pickup_point_id == pickup_point_id,
            RentalRateModel.return_point_id == return_point_id,
            RentalRateModel.container_id == container_id,
            RentalRateModel.effective_from == effective_from,
            RentalRateModel.effective_to == effective_to,
        )
        if exclude_id is not None:
            stmt = stmt.where(RentalRateModel.id != exclude_id)
        if (await session.execute(stmt)).scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="Rental rate for this match and period already exists")

    async def create(self, session: AsyncSession, data: RentalRateCreate) -> RentalRateResponse:
        await self._validate(
            session, data.pickup_point_id, data.return_point_id, data.container_id,
            data.effective_from, data.effective_to,
        )
        return await super().create(session, data)  # type: ignore[return-value]

    async def update(self, session: AsyncSession, id: int, data: RentalRateUpdate) -> RentalRateResponse:  # noqa: A002
        await self._validate(
            session, data.pickup_point_id, data.return_point_id, data.container_id,
            data.effective_from, data.effective_to, exclude_id=id,
        )
        return await super().update(session, id, data)  # type: ignore[return-value]

    async def patch(self, session: AsyncSession, id: int, data: RentalRatePatch) -> RentalRateResponse:  # noqa: A002
        current = await self._get_or_404(session, id)
        dump = data.model_dump(exclude_unset=True)

        def _effective(key: str, fallback):
            return dump.get(key) if dump.get(key) is not None else fallback

        await self._validate(
            session,
            _effective("pickup_point_id", current.pickup_point_id),
            _effective("return_point_id", current.return_point_id),
            _effective("container_id", current.container_id),
            _effective("effective_from", current.effective_from),
            _effective("effective_to", current.effective_to),
            exclude_id=id,
        )
        return await super().patch(session, id, data)  # type: ignore[return-value]


crud_rental_rates = CRUDRentalRates()
