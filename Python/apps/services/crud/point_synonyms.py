import json
from collections.abc import Awaitable
from typing import cast

from fastapi import HTTPException

from entrypoints.admin.schemas.data_browser import (
    PointSynonymCreate,
    PointSynonymPatch,
    PointSynonymResponse,
    PointSynonymUpdate,
)
from pydantic import BaseModel
from services.crud.base import CRUDBase
from shared.models.lang import Lang
from shared.orm.point_synonym import PointSynonymApplyMode, PointSynonymModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

_DUPLICATE_DETAIL = "Point synonym with this lang, origin and apply mode already exists"


class CRUDPointSynonyms(CRUDBase):
    model = PointSynonymModel
    create_schema = PointSynonymCreate
    update_schema = PointSynonymUpdate
    patch_schema = PointSynonymPatch
    response_schema = PointSynonymResponse

    def _build_instance(self, data: PointSynonymCreate) -> PointSynonymModel:
        return PointSynonymModel(
            lang=data.lang,
            origin=data.origin,
            synonyms=json.dumps(data.synonyms, ensure_ascii=False),
            apply_mode=data.apply_mode,
        )

    def _apply_update(self, model: PointSynonymModel, data: PointSynonymUpdate) -> None:
        model.lang = data.lang
        model.origin = data.origin
        model.synonyms = json.dumps(data.synonyms, ensure_ascii=False)
        model.apply_mode = data.apply_mode

    def _apply_patch(self, model: PointSynonymModel, data: PointSynonymPatch) -> None:
        updates = data.model_dump(exclude_unset=True)
        effective_origin = updates.get("origin") or model.origin
        origin_key = effective_origin.casefold()
        for key, value in updates.items():
            if value is None:
                continue
            if key == "synonyms":
                value = [synonym for synonym in value if synonym.casefold() != origin_key]
                setattr(model, key, json.dumps(value, ensure_ascii=False))
            else:
                setattr(model, key, value)
        if "origin" in updates and "synonyms" not in updates:
            # Origin-only patch: re-filter the stored synonyms against the
            # new origin so no dead synonym-equal-to-origin entry survives.
            stored = [s for s in json.loads(model.synonyms) if s.casefold() != origin_key]
            model.synonyms = json.dumps(stored, ensure_ascii=False)

    async def _write_or_conflict(
        self,
        session: AsyncSession,
        operation: Awaitable[BaseModel],
        *,
        lang: Lang,
        origin: str,
        apply_mode: PointSynonymApplyMode,
        exclude_id: int | None = None,
    ) -> PointSynonymResponse:
        """Run a write, converting a unique-index race into a clean 409.

        The duplicate check before the write closes the common case, but two
        concurrent transactions can both pass it (there is no row to lock yet)
        and the second INSERT then fails on the unique index at flush time.
        Only an integrity failure that leaves the triple taken is a conflict;
        anything else is re-raised, not masked as 409. The rollback leaves the
        session usable for the re-check and exit.
        """
        try:
            result = await operation
        except IntegrityError:
            await session.rollback()
            await self.ensure_unique(session, lang, origin, apply_mode, exclude_id=exclude_id)
            raise
        return cast(PointSynonymResponse, result)

    async def create(self, session: AsyncSession, data: PointSynonymCreate) -> PointSynonymResponse:
        return await self._write_or_conflict(
            session, super().create(session, data), lang=data.lang, origin=data.origin, apply_mode=data.apply_mode
        )

    async def update(
        self, session: AsyncSession, id: int, data: PointSynonymUpdate  # noqa: A002
    ) -> PointSynonymResponse:
        return await self._write_or_conflict(
            session,
            super().update(session, id, data),
            lang=data.lang,
            origin=data.origin,
            apply_mode=data.apply_mode,
            exclude_id=id,
        )

    async def patch(
        self, session: AsyncSession, id: int, data: PointSynonymPatch  # noqa: A002
    ) -> PointSynonymResponse:
        current = await self._get_or_404(session, id)
        return await self._write_or_conflict(
            session,
            super().patch(session, id, data),
            lang=data.lang or current.lang,
            origin=data.origin or current.origin,
            apply_mode=data.apply_mode or current.apply_mode,
            exclude_id=id,
        )

    async def ensure_unique(
        self,
        session: AsyncSession,
        lang: Lang,
        origin: str,
        apply_mode: PointSynonymApplyMode,
        exclude_id: int | None = None,
    ) -> None:
        stmt = select(PointSynonymModel.id).where(
            PointSynonymModel.lang == lang,
            PointSynonymModel.origin == origin,
            PointSynonymModel.apply_mode == apply_mode,
        )
        if exclude_id is not None:
            stmt = stmt.where(PointSynonymModel.id != exclude_id)
        if (await session.execute(stmt)).scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail=_DUPLICATE_DETAIL)

    async def ensure_patch_unique(
        self, session: AsyncSession, synonym_id: int, data: PointSynonymPatch
    ) -> None:
        current: PointSynonymModel = await self._get_or_404(session, synonym_id)
        await self.ensure_unique(
            session,
            lang=data.lang or current.lang,
            origin=data.origin or current.origin,
            apply_mode=data.apply_mode or current.apply_mode,
            exclude_id=synonym_id,
        )


crud_point_synonyms = CRUDPointSynonyms()
