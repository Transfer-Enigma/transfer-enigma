import json
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError
from services.crud.exceptions import CrudConflictError, CrudNotFoundError
from services.crud.point_synonyms import crud_point_synonyms
from shared.database import Database
from shared.models.crud.point_synonyms import PointSynonymCreate, PointSynonymPatch
from shared.models.lang import Lang
from shared.orm.point_synonym import PointSynonymApplyMode, PointSynonymModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession


def test_point_synonym_payload_normalizes_and_deduplicates():
    payload = PointSynonymCreate(
        lang=" ru ", origin=" Владивосток ", synonyms=["Владивосток-Южный ", "Владивосток-Южный", ""],
        apply_mode="LOAD",
    )
    assert payload.lang is Lang.RU
    assert payload.origin == "Владивосток"
    assert payload.synonyms == ["Владивосток-Южный"]


@pytest.mark.asyncio
async def test_point_synonym_crud_round_trip(sqlite_session: AsyncSession):
    payload = PointSynonymCreate(
        lang="EN", origin="Vladivostok", synonyms=["Vladivostok South"], apply_mode="SEARCH"
    )
    created = await crud_point_synonyms.create(sqlite_session, payload)
    assert created.origin == "Vladivostok"
    stored = (await sqlite_session.execute(select(PointSynonymModel))).scalar_one()
    assert stored.lang is Lang.EN
    assert stored.apply_mode is PointSynonymApplyMode.SEARCH
    assert stored.synonyms == '["Vladivostok South"]'
    patched = await crud_point_synonyms.patch(
        sqlite_session,
        created.id,
        PointSynonymPatch(synonyms=["South Vladivostok"]),
    )
    assert json.loads(patched.synonyms) == ["South Vladivostok"]


def _payload(origin: str = "Vladivostok", lang: str = "EN") -> PointSynonymCreate:
    return PointSynonymCreate(lang=lang, origin=origin, synonyms=[], apply_mode="SEARCH")


@pytest.mark.asyncio
async def test_duplicate_create_is_rejected_with_conflict(sqlite_session: AsyncSession):
    await crud_point_synonyms.create(sqlite_session, _payload())

    with pytest.raises(CrudConflictError):
        await crud_point_synonyms.create(sqlite_session, _payload())


@pytest.mark.asyncio
async def test_same_pair_other_language_or_mode_is_accepted(sqlite_session: AsyncSession):
    created = await crud_point_synonyms.create(sqlite_session, _payload())
    await crud_point_synonyms.create(sqlite_session, _payload(lang="RU"))
    await crud_point_synonyms.create(
        sqlite_session,
        PointSynonymCreate(lang="EN", origin="Vladivostok", synonyms=[], apply_mode="LOAD"),
    )
    # A patch that leaves the unique triple untouched is accepted.
    patched = await crud_point_synonyms.patch(
        sqlite_session, created.id, PointSynonymPatch(synonyms=["South"])
    )
    assert patched.origin == "Vladivostok"
    other = await crud_point_synonyms.create(sqlite_session, _payload(origin="Ussuriysk"))
    with pytest.raises(CrudConflictError):
        await crud_point_synonyms.patch(
            sqlite_session, other.id, PointSynonymPatch(origin="Vladivostok")
        )


@pytest.mark.asyncio
async def test_same_pair_coexists_under_all_modes_but_triple_duplicate_is_conflict(
    sqlite_db: Database,
):
    async with sqlite_db.session_context() as session:
        for mode in PointSynonymApplyMode:
            await crud_point_synonyms.create(
                session,
                PointSynonymCreate(lang="RU", origin="Москва", synonyms=[], apply_mode=mode.value),
            )

    async with sqlite_db.session_context() as session:
        rows = (await session.execute(select(PointSynonymModel))).scalars().all()
        assert {row.apply_mode for row in rows} == set(PointSynonymApplyMode)

    async with sqlite_db.session_context() as session:
        with pytest.raises(CrudConflictError):
            await crud_point_synonyms.create(
                session,
                PointSynonymCreate(lang="RU", origin="Москва", synonyms=[], apply_mode="SEARCH"),
            )


@pytest.mark.asyncio
async def test_patch_unique_checks_the_values_the_row_would_end_up_with(
    sqlite_session: AsyncSession,
):
    first = await crud_point_synonyms.create(sqlite_session, _payload(origin="Vladivostok"))
    second = await crud_point_synonyms.create(sqlite_session, _payload(origin="Ussuriysk"))
    with pytest.raises(CrudConflictError):
        await crud_point_synonyms.patch(
            sqlite_session, second.id, PointSynonymPatch(origin="Vladivostok")
        )
    await crud_point_synonyms.patch(sqlite_session, second.id, PointSynonymPatch(origin="Novosibirsk"))
    await crud_point_synonyms.patch(sqlite_session, first.id, PointSynonymPatch(synonyms=["South"]))
    await crud_point_synonyms.create(
        sqlite_session,
        PointSynonymCreate(lang="EN", origin="Vladivostok", synonyms=[], apply_mode="LOAD"),
    )
    with pytest.raises(CrudConflictError):
        await crud_point_synonyms.patch(
            sqlite_session,
            second.id,
            PointSynonymPatch(origin="Vladivostok", apply_mode="LOAD"),
        )
    await crud_point_synonyms.patch(
        sqlite_session, second.id, PointSynonymPatch(apply_mode="SEARCH_MERGE")
    )


def test_origin_is_stripped_before_the_length_constraints():
    # The raw value is 101 chars (over ``max_length=100``) but stores as "V".
    payload = PointSynonymCreate(lang="EN", origin="V" + " " * 100, synonyms=[], apply_mode="SEARCH")
    assert payload.origin == "V"


def test_create_rejects_an_unknown_lang():
    with pytest.raises(ValidationError):
        PointSynonymCreate(lang="XX", origin="Vladivostok", synonyms=[], apply_mode="SEARCH")


def test_patch_rejects_an_explicit_null_origin():
    with pytest.raises(ValidationError):
        PointSynonymPatch(origin=None)


def test_create_rejects_brackets_in_origin_and_synonyms():
    with pytest.raises(ValidationError):
        PointSynonymCreate(lang="EN", origin="Vladivostok (port)", synonyms=[], apply_mode="SEARCH")
    with pytest.raises(ValidationError):
        PointSynonymCreate(lang="EN", origin="Vladi(stok)", synonyms=[], apply_mode="SEARCH")
    with pytest.raises(ValidationError):
        PointSynonymCreate(
            lang="EN", origin="Vladivostok", synonyms=["South (terminal)"], apply_mode="SEARCH"
        )


def test_patch_rejects_brackets_in_origin_and_synonyms():
    with pytest.raises(ValidationError):
        PointSynonymPatch(origin="Vladi(stok)")
    with pytest.raises(ValidationError):
        PointSynonymPatch(synonyms=["South (Vladivostok)"])


@pytest.mark.asyncio
async def test_create_race_on_the_unique_index_is_conflict(sqlite_db: Database):
    # The first row stands in for a concurrent transaction that won the race:
    # the second transaction's duplicate check passes before that commit, so
    # its INSERT fails on the unique index at flush time.
    async with sqlite_db.session_context() as session:
        await crud_point_synonyms.create(session, _payload())
    async with sqlite_db.session_context() as session:
        with pytest.raises(CrudConflictError):
            await crud_point_synonyms.create(session, _payload())


@pytest.mark.asyncio
async def test_update_race_on_the_unique_index_is_conflict(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        await crud_point_synonyms.create(session, _payload())
        second = await crud_point_synonyms.create(session, _payload(origin="Ussuriysk"))
    async with sqlite_db.session_context() as session:
        with pytest.raises(CrudConflictError):
            await crud_point_synonyms.update(
                session,
                second.id,
                PointSynonymCreate(lang="EN", origin="Vladivostok", synonyms=[], apply_mode="SEARCH"),
            )


def test_create_drops_a_synonym_equal_to_the_origin():
    payload = PointSynonymCreate(
        lang="EN", origin="Vladivostok", synonyms=["vladivostok", "VLADIVOSTOK", "South"], apply_mode="SEARCH"
    )
    assert payload.synonyms == ["South"]


@pytest.mark.asyncio
async def test_patch_race_on_the_unique_index_is_conflict(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        await crud_point_synonyms.create(session, _payload())
        second = await crud_point_synonyms.create(session, _payload(origin="Ussuriysk"))
    async with sqlite_db.session_context() as session:
        with pytest.raises(CrudConflictError):
            await crud_point_synonyms.patch(session, second.id, PointSynonymPatch(origin="Vladivostok"))


@pytest.mark.asyncio
async def test_patch_drops_synonyms_equal_to_the_origin(sqlite_session: AsyncSession):
    created = await crud_point_synonyms.create(
        sqlite_session,
        PointSynonymCreate(lang="EN", origin="Vladivostok", synonyms=["South"], apply_mode="SEARCH"),
    )
    patched = await crud_point_synonyms.patch(
        sqlite_session,
        created.id,
        PointSynonymPatch(synonyms=["vladivostok", "North"]),
    )
    assert json.loads(patched.synonyms) == ["North"]
    patched = await crud_point_synonyms.patch(
        sqlite_session,
        created.id,
        PointSynonymPatch(origin="North", synonyms=["north", "East"]),
    )
    assert patched.origin == "North"
    assert json.loads(patched.synonyms) == ["East"]
    patched = await crud_point_synonyms.patch(sqlite_session, created.id, PointSynonymPatch(origin="East"))
    assert patched.origin == "East"
    assert json.loads(patched.synonyms) == []


@pytest.mark.asyncio
async def test_patch_race_on_lang_and_origin_pair_is_conflict(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        await crud_point_synonyms.create(session, _payload(lang="RU"))
        second = await crud_point_synonyms.create(session, _payload(origin="Ussuriysk"))
    async with sqlite_db.session_context() as session:
        with pytest.raises(CrudConflictError):
            await crud_point_synonyms.patch(
                session, second.id, PointSynonymPatch(lang="RU", origin="Vladivostok")
            )


@pytest.mark.asyncio
async def test_create_integrity_error_without_taken_pair_is_reraised(sqlite_db: Database):
    # Only a confirmed-taken (lang, origin) pair becomes a conflict; any other
    # integrity failure must surface as itself, not as a duplicate conflict.
    async with sqlite_db.session_context() as session:
        with (
            patch.object(
                type(session), "flush", new=AsyncMock(side_effect=IntegrityError("INSERT", {}, Exception("boom")))
            ),
            pytest.raises(IntegrityError),
        ):
            await crud_point_synonyms.create(session, _payload(origin="Novosibirsk"))


@pytest.mark.asyncio
async def test_patch_mode_race_on_taken_triple_is_conflict(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        await crud_point_synonyms.create(session, _payload())
        load_row = await crud_point_synonyms.create(
            session,
            PointSynonymCreate(lang="EN", origin="Vladivostok", synonyms=[], apply_mode="LOAD"),
        )
    async with sqlite_db.session_context() as session:
        with pytest.raises(CrudConflictError):
            await crud_point_synonyms.patch(
                session, load_row.id, PointSynonymPatch(apply_mode="SEARCH")
            )


@pytest.mark.asyncio
async def test_patch_integrity_error_reraises_without_touching_expired_model(sqlite_db: Database):
    # The conflict lambda must reuse the effective values captured before the
    # write: after rollback the model is expired, and re-reading its unique
    # fields (all absent from this patch) would lazy-load in async context.
    async with sqlite_db.session_context() as session:
        created = await crud_point_synonyms.create(session, _payload())
    async with sqlite_db.session_context() as session:
        with (
            patch.object(
                type(session),
                "flush",
                new=AsyncMock(side_effect=IntegrityError("UPDATE", {}, Exception("boom"))),
            ),
            pytest.raises(IntegrityError),
        ):
            await crud_point_synonyms.patch(
                session, created.id, PointSynonymPatch(synonyms=["North"])
            )


@pytest.mark.asyncio
async def test_update_of_missing_synonym_is_not_found(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        with pytest.raises(CrudNotFoundError):
            await crud_point_synonyms.update(
                session,
                9999,
                PointSynonymCreate(lang="EN", origin="Vladivostok", synonyms=[], apply_mode="SEARCH"),
            )
