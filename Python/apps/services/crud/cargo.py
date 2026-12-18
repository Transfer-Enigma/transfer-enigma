from typing import Protocol, cast

from fastapi import HTTPException

from entrypoints.admin.schemas.data_browser import (
    CargoCodeMappingCreate,
    CargoCodeMappingPatch,
    CargoCodeMappingResponse,
    CargoCodeMappingUpdate,
    CargoGuardCreate,
    CargoGuardPatch,
    CargoGuardResponse,
    CargoGuardUpdate,
    CargoSanctionCreate,
    CargoSanctionPatch,
    CargoSanctionResponse,
    CargoSanctionUpdate,
)
from pydantic import BaseModel
from services.crud.base import CRUDBase
from shared.orm.cargo import CargoCodeMappingModel, CargoGuardModel, CargoSanctionModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


class _HasCode(Protocol):
    code: str | None


class CargoCodeCRUDBase(CRUDBase):
    async def _ensure_code_unique(
        self, session: AsyncSession, code: str, exclude_id: int | None = None
    ) -> None:
        stmt = select(self.model.id).where(self.model.code == code)  # type: ignore[attr-defined]
        if exclude_id is not None:
            stmt = stmt.where(self.model.id != exclude_id)  # type: ignore[attr-defined]
        if (await session.execute(stmt)).scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="Cargo code already exists")

    async def create(self, session: AsyncSession, data: BaseModel) -> BaseModel:
        await self._ensure_code_unique(session, str(cast(_HasCode, data).code))
        return await super().create(session, data)

    async def update(self, session: AsyncSession, id: int, data: BaseModel) -> BaseModel:  # noqa: A002
        await self._ensure_code_unique(session, str(cast(_HasCode, data).code), exclude_id=id)
        return await super().update(session, id, data)

    async def patch(self, session: AsyncSession, id: int, data: BaseModel) -> BaseModel:  # noqa: A002
        current = await self._get_or_404(session, id)
        await self._ensure_code_unique(session, str(cast(_HasCode, data).code or current.code), exclude_id=id)
        return await super().patch(session, id, data)


class CRUDCargoSanctions(CargoCodeCRUDBase):
    model = CargoSanctionModel
    create_schema = CargoSanctionCreate
    update_schema = CargoSanctionUpdate
    patch_schema = CargoSanctionPatch
    response_schema = CargoSanctionResponse


class CRUDCargoGuards(CargoCodeCRUDBase):
    model = CargoGuardModel
    create_schema = CargoGuardCreate
    update_schema = CargoGuardUpdate
    patch_schema = CargoGuardPatch
    response_schema = CargoGuardResponse


class CRUDCargoCodeMappings(CargoCodeCRUDBase):
    model = CargoCodeMappingModel
    create_schema = CargoCodeMappingCreate
    update_schema = CargoCodeMappingUpdate
    patch_schema = CargoCodeMappingPatch
    response_schema = CargoCodeMappingResponse


crud_cargo_sanctions = CRUDCargoSanctions()
crud_cargo_guards = CRUDCargoGuards()
crud_cargo_code_mappings = CRUDCargoCodeMappings()
