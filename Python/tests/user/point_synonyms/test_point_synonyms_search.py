import json

import pytest
from entrypoints.user.api.v3.points.get import point_synonyms
from entrypoints.user.dependencies.auth_context import AuthContext
from services.point_synonyms.apply import load_search_synonyms
from shared.models.lang import Lang
from shared.orm.point_synonym import PointSynonymApplyMode, PointSynonymModel
from sqlalchemy.ext.asyncio import AsyncSession


def _rule(lang: Lang, origin: str, synonyms: list[str], mode: PointSynonymApplyMode) -> PointSynonymModel:
    return PointSynonymModel(
        lang=lang,
        origin=origin,
        synonyms=json.dumps(synonyms, ensure_ascii=False),
        apply_mode=mode,
    )


@pytest.mark.asyncio
async def test_load_search_synonyms_returns_only_search_rules(sqlite_session: AsyncSession):
    sqlite_session.add_all(
        [
            _rule(Lang.EN, "Vladivostok", ["Vladivostok South"], PointSynonymApplyMode.SEARCH),
            _rule(Lang.RU, "Москва", ["Moscow"], PointSynonymApplyMode.LOAD),
        ]
    )
    await sqlite_session.commit()

    rules = await load_search_synonyms(sqlite_session)

    assert [rule.origin for rule in rules] == ["Vladivostok"]


@pytest.mark.asyncio
async def test_point_synonyms_endpoint_returns_grouped_search_rules(sqlite_session: AsyncSession):
    sqlite_session.add_all(
        [
            _rule(Lang.EN, "Vladivostok", ["Vladivostok South"], PointSynonymApplyMode.SEARCH),
            _rule(Lang.EN, "Ussuriysk", [], PointSynonymApplyMode.LOAD),
            # Legacy row: port suffixes in the origin and synonyms are stripped on read.
            _rule(
                Lang.EN,
                "South (port)",
                ["", "Porthole (east)", "Porthole", "SOUTH"],
                PointSynonymApplyMode.SEARCH,
            ),
            # Empty after stripping: dropped.
            _rule(Lang.EN, "(port)", ["Porthole"], PointSynonymApplyMode.SEARCH),
        ]
    )
    await sqlite_session.commit()

    response = await point_synonyms(auth=AuthContext(), db_session=sqlite_session)

    assert sorted((item.model_dump(mode="json") for item in response), key=lambda item: item["origin"]) == [
        {"lang": "EN", "origin": "South", "synonyms": ["Porthole"]},
        {"lang": "EN", "origin": "Vladivostok", "synonyms": ["Vladivostok South"]},
    ]
