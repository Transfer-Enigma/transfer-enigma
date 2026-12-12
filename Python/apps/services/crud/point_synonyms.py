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
from shared.orm.point_synonym import PointSynonymLang, PointSynonymModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

_DUPLICATE_DETAIL = "Point synonym with this lang and origin already exists"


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
        # Effective origin computed up front, independent of field order:
        # the patched origin when present, otherwise the stored one.
        effective_origin = updates.get("origin") or model.origin
        origin_key = effective_origin.casefold()
        for key, value in updates.items():
            if value is None:
                continue
            if key == "synonyms":
                # Drop synonyms equal to the origin, mirroring the
                # create/update model validator.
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
        lang: PointSynonymLang,
        origin: str,
        exclude_id: int | None = None,
    ) -> PointSynonymResponse:
        """Run a write, converting a unique-index race into a clean 409.

        ``ensure_unique`` closes the common case, but two concurrent
        transactions can both pass its SELECT (there is no row to lock yet)
        and the second INSERT then fails on the unique index at flush time.
        Only an integrity failure that leaves the ``(lang, origin)`` pair
        taken is a conflict; anything else is re-raised, not masked as 409.
        The rollback leaves the session usable for the re-check and exit.
        """
        try:
            result = await operation
        except IntegrityError:
            await session.rollback()
            await self.ensure_unique(session, lang, origin, exclude_id=exclude_id)
            raise
        return cast(PointSynonymResponse, result)

    async def create(self, session: AsyncSession, data: PointSynonymCreate) -> PointSynonymResponse:
        return await self._write_or_conflict(
            session, super().create(session, data), lang=data.lang, origin=data.origin
        )

    async def update(
        self, session: AsyncSession, id: int, data: PointSynonymUpdate  # noqa: A002
    ) -> PointSynonymResponse:
        return await self._write_or_conflict(
            session, super().update(session, id, data), lang=data.lang, origin=data.origin, exclude_id=id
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
            exclude_id=id,
        )

    async def ensure_unique(
        self,
        session: AsyncSession,
        lang: PointSynonymLang,
        origin: str,
        exclude_id: int | None = None,
    ) -> None:
        """Raise 409 when another row already owns this ``(lang, origin)`` pair.

        The check runs before the write so the usual duplicate gets a clean 409
        instead of an unhandled ``IntegrityError`` (500); writes convert the
        remaining concurrent race to the same 409 (see ``_write_or_conflict``).
        """
        stmt = select(PointSynonymModel.id).where(
            PointSynonymModel.lang == lang,
            PointSynonymModel.origin == origin,
        )
        if exclude_id is not None:
            stmt = stmt.where(PointSynonymModel.id != exclude_id)
        if (await session.execute(stmt)).scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail=_DUPLICATE_DETAIL)

    async def ensure_patch_unique(
        self, session: AsyncSession, synonym_id: int, data: PointSynonymPatch
    ) -> None:
        """Same as :meth:`ensure_unique` for a partial update, using the values the row would end up with."""
        current: PointSynonymModel = await self._get_or_404(session, synonym_id)
        await self.ensure_unique(
            session,
            lang=data.lang or current.lang,
            origin=data.origin or current.origin,
            exclude_id=synonym_id,
        )


crud_point_synonyms = CRUDPointSynonyms()
