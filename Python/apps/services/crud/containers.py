from collections.abc import Awaitable
from typing import Any, cast

from fastapi import HTTPException
from starlette.status import HTTP_409_CONFLICT

from entrypoints.admin.schemas.data_browser import (
    ContainerCreate,
    ContainerPatch,
    ContainerResponse,
)
from pydantic import BaseModel
from services.crud.base import CRUDBase, FilterDef
from shared.models.container_designation import normalize_container_suffix
from shared.orm.container import ContainerModel
from shared.orm.drop import DropModel
from shared.orm.route import PriceModel, ServicePriceModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

_DUPLICATE_DETAIL = "Container with this size, type and weight range already exists"
_IN_USE_DETAIL = "Container is used by prices, service prices or drop-offs and cannot be deleted"


class CRUDContainer(CRUDBase):
    model = ContainerModel
    create_schema = ContainerCreate
    update_schema = ContainerCreate
    patch_schema = ContainerPatch
    response_schema = ContainerResponse
    list_filters = [
        FilterDef("size", "size", "eq"),
        FilterDef("weight_from", "weight_from", "gte"),
        FilterDef("weight_to", "weight_to", "lte"),
    ]

    def _build_instance(self, data: ContainerCreate) -> ContainerModel:
        return ContainerModel(
            size=data.size,
            weight_from=data.weight_from,
            weight_to=data.weight_to,
            name=data.name.strip(),
            type=normalize_container_suffix(data.type),
        )

    def _apply_update(self, model: ContainerModel, data: ContainerCreate) -> None:
        model.size = data.size
        model.weight_from = data.weight_from
        model.weight_to = data.weight_to
        model.name = data.name.strip()
        model.type = normalize_container_suffix(data.type)

    def _apply_patch(self, model: ContainerModel, data: ContainerPatch) -> None:
        if data.size is not None:
            model.size = data.size
        if data.weight_from is not None:
            model.weight_from = data.weight_from
        if data.weight_to is not None:
            model.weight_to = data.weight_to
        if data.name is not None:
            model.name = data.name.strip()
        if data.type is not None:
            model.type = normalize_container_suffix(data.type)

    async def _write_or_conflict(
        self,
        session: AsyncSession,
        operation: Awaitable[BaseModel],
        *,
        size: int,
        container_type: str,
        weight_from: float,
        weight_to: float,
        exclude_id: int | None = None,
    ) -> ContainerResponse:
        try:
            result = await operation
        except IntegrityError:
            await session.rollback()
            await self.ensure_unique(
                session, size, container_type, weight_from, weight_to, exclude_id=exclude_id
            )
            raise
        return cast(ContainerResponse, result)

    async def ensure_unique(
        self,
        session: AsyncSession,
        size: int,
        container_type: str,
        weight_from: float,
        weight_to: float,
        exclude_id: int | None = None,
    ) -> None:
        container_type = normalize_container_suffix(container_type)
        stmt = select(ContainerModel.id).where(
            ContainerModel.size == size,
            ContainerModel.type == container_type,
            ContainerModel.weight_from == weight_from,
            ContainerModel.weight_to == weight_to,
        )
        if exclude_id is not None:
            stmt = stmt.where(ContainerModel.id != exclude_id)
        if (await session.execute(stmt)).scalar_one_or_none() is not None:
            raise HTTPException(status_code=HTTP_409_CONFLICT, detail=_DUPLICATE_DETAIL)

    async def create(self, session: AsyncSession, data: ContainerCreate) -> ContainerResponse:
        container_type = normalize_container_suffix(data.type)
        await self.ensure_unique(session, data.size, container_type, data.weight_from, data.weight_to)
        return await self._write_or_conflict(
            session,
            super().create(session, data),
            size=data.size,
            container_type=container_type,
            weight_from=data.weight_from,
            weight_to=data.weight_to,
        )

    async def update(self, session: AsyncSession, id: int, data: ContainerCreate) -> ContainerResponse:  # noqa: A002
        container_type = normalize_container_suffix(data.type)
        await self.ensure_unique(
            session, data.size, container_type, data.weight_from, data.weight_to, exclude_id=id
        )
        return await self._write_or_conflict(
            session,
            super().update(session, id, data),
            size=data.size,
            container_type=container_type,
            weight_from=data.weight_from,
            weight_to=data.weight_to,
            exclude_id=id,
        )

    async def patch(self, session: AsyncSession, id: int, data: ContainerPatch) -> ContainerResponse:  # noqa: A002
        current = await self._get_or_404(session, id)
        size = data.size if data.size is not None else current.size
        container_type = (
            normalize_container_suffix(data.type) if data.type is not None else str(current.type).strip().upper()
        )
        weight_from = data.weight_from if data.weight_from is not None else current.weight_from
        weight_to = data.weight_to if data.weight_to is not None else current.weight_to
        await self.ensure_unique(
            session, size, container_type, weight_from, weight_to, exclude_id=id
        )
        return await self._write_or_conflict(
            session,
            super().patch(session, id, data),
            size=size,
            container_type=container_type,
            weight_from=weight_from,
            weight_to=weight_to,
            exclude_id=id,
        )

    async def delete(self, session: AsyncSession, id: int) -> None:  # noqa: A002
        await self._get_or_404(session, id)
        for model in (PriceModel, ServicePriceModel, DropModel):
            stmt = select(model.id).where(model.container_id == id)  # type: ignore[attr-defined]
            if (await session.execute(stmt)).scalar_one_or_none() is not None:
                raise HTTPException(status_code=HTTP_409_CONFLICT, detail=_IN_USE_DETAIL)
        await super().delete(session, id)

    def _apply_list_filters(self, stmt: Any, **filters: Any) -> Any:
        stmt = super()._apply_list_filters(stmt, **filters)
        type_filter = filters.get("type")
        if type_filter is not None and type_filter != "":
            stmt = stmt.where(ContainerModel.type == normalize_container_suffix(str(type_filter)))
        return stmt


crud_containers = CRUDContainer()
