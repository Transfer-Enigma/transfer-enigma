import json

import pytest
from pandas import DataFrame
from services.routes_loading.detail.uploader import load_synonyms
from services.routes_loading.processor import parse_synonyms_sheet
from shared.models.lang import Lang
from shared.orm.point_synonym import PointSynonymApplyMode, PointSynonymModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

COLUMNS = ["origin", "lang", "type", "v1", "v2", "v3"]


def _sheet(rows: list[list]) -> DataFrame:
    return DataFrame(rows, columns=COLUMNS)


def test_parse_valid_rows_for_both_languages():
    rules, invalid = parse_synonyms_sheet(
        _sheet(
            [
                ["Vladivostok", "EN", "LOAD", "Vladivostok South", "Vladivostok-South", ""],
                ["Владивосток", "RU", "SEARCH", "Владивосток-Южный", "", ""],
            ]
        )
    )

    assert invalid == []
    assert rules == {
        PointSynonymApplyMode.LOAD: [
            (0, Lang.EN, "Vladivostok", ["Vladivostok South", "Vladivostok-South"], PointSynonymApplyMode.LOAD)
        ],
        PointSynonymApplyMode.SEARCH: [
            (1, Lang.RU, "Владивосток", ["Владивосток-Южный"], PointSynonymApplyMode.SEARCH)
        ],
    }


def test_parse_strips_cells_and_skips_blank_rows():
    rules, invalid = parse_synonyms_sheet(
        _sheet(
            [
                [None, None, None, None, None, None],
                ["  Vladivostok ", " en ", " load ", " Vladivostok South ", "", ""],
                ["", "", "", "", "", ""],
            ]
        )
    )

    assert invalid == []
    assert rules == {
        PointSynonymApplyMode.LOAD: [(1, Lang.EN, "Vladivostok", ["Vladivostok South"], PointSynonymApplyMode.LOAD)]
    }


def test_parse_rejects_rows_failing_language_or_script_checks():
    rules, invalid = parse_synonyms_sheet(
        _sheet(
            [
                ["Vladivostok", "DE", "LOAD", "South", "", ""],
                ["Владивосток", "EN", "LOAD", "South", "", ""],
                ["Vladivostok", "RU", "LOAD", "Южный", "", ""],
                ["Vladivostok (South)", "EN", "LOAD", "South", "", ""],
                ["Vladivostok", "EN", "LOAD", "Южный", "", ""],
                ["", "EN", "LOAD", "South", "", ""],
                ["Vladivostok", "EN", "MERGE", "South", "", ""],
            ]
        )
    )

    assert rules == {}
    assert invalid == [0, 1, 2, 3, 4, 5, 6]


def test_parse_cleans_variants_and_merges_duplicate_rows():
    rules, invalid = parse_synonyms_sheet(
        _sheet(
            [
                ["Vladivostok", "EN", "LOAD", " South ", "vladivostok", "South"],
                ["Vladivostok", "EN", "LOAD", "North", "", ""],
            ]
        )
    )

    assert invalid == []
    assert rules == {
        PointSynonymApplyMode.LOAD: [(0, Lang.EN, "Vladivostok", ["South", "North"], PointSynonymApplyMode.LOAD)]
    }


def test_parse_keeps_an_origin_only_row():
    rules, invalid = parse_synonyms_sheet(_sheet([["Vladivostok", "EN", "SEARCH", "", "", ""]]))

    assert invalid == []
    assert rules == {PointSynonymApplyMode.SEARCH: [(0, Lang.EN, "Vladivostok", [], PointSynonymApplyMode.SEARCH)]}


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", list(PointSynonymApplyMode))
async def test_load_synonyms_creates_rows(sqlite_session: AsyncSession, mode: PointSynonymApplyMode):
    await load_synonyms(
        sqlite_session,
        {mode: [(0, Lang.EN, "Vladivostok", ["Vladivostok South"], mode)]},
    )

    stored = (await sqlite_session.execute(select(PointSynonymModel))).scalar_one()
    assert stored.lang is Lang.EN
    assert stored.origin == "Vladivostok"
    assert stored.apply_mode is mode
    assert json.loads(stored.synonyms) == ["Vladivostok South"]


@pytest.mark.asyncio
async def test_load_synonyms_unions_into_an_existing_row_of_the_same_mode(sqlite_session: AsyncSession):
    sqlite_session.add(
        PointSynonymModel(
            lang=Lang.EN,
            origin="Vladivostok",
            synonyms=json.dumps(["South"]),
            apply_mode=PointSynonymApplyMode.SEARCH_MERGE,
        )
    )
    await sqlite_session.flush()

    await load_synonyms(
        sqlite_session,
        {
            PointSynonymApplyMode.SEARCH_MERGE: [
                (0, Lang.EN, "Vladivostok", ["North", "South"], PointSynonymApplyMode.SEARCH_MERGE)
            ]
        },
    )

    stored = (await sqlite_session.execute(select(PointSynonymModel))).scalar_one()
    assert json.loads(stored.synonyms) == ["South", "North"]


@pytest.mark.asyncio
async def test_load_synonyms_creates_an_independent_row_for_another_mode(sqlite_session: AsyncSession):
    sqlite_session.add(
        PointSynonymModel(
            lang=Lang.EN,
            origin="Vladivostok",
            synonyms=json.dumps(["South"]),
            apply_mode=PointSynonymApplyMode.SEARCH,
        )
    )
    await sqlite_session.flush()

    await load_synonyms(
        sqlite_session,
        {
            PointSynonymApplyMode.SEARCH_MERGE: [
                (3, Lang.EN, "Vladivostok", ["North"], PointSynonymApplyMode.SEARCH_MERGE)
            ]
        },
    )

    rows = (await sqlite_session.execute(select(PointSynonymModel))).scalars().all()
    by_mode = {row.apply_mode: row for row in rows}
    assert set(by_mode) == {PointSynonymApplyMode.SEARCH, PointSynonymApplyMode.SEARCH_MERGE}
    assert json.loads(by_mode[PointSynonymApplyMode.SEARCH].synonyms) == ["South"]
    assert json.loads(by_mode[PointSynonymApplyMode.SEARCH_MERGE].synonyms) == ["North"]
