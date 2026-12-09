import json

import pytest
from entrypoints.user.api.v2.points.get import point_synonyms
from entrypoints.user.dependencies.auth_context import AuthContext
from services.point_synonyms.apply import load_search_synonyms
from shared.orm.point_synonym import PointSynonymApplyMode, PointSynonymLang, PointSynonymModel
from sqlalchemy.ext.asyncio import AsyncSession


def _rule(lang: PointSynonymLang, origin: str, synonyms: list[str], mode: PointSynonymApplyMode) -> PointSynonymModel:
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
            _rule(PointSynonymLang.EN, "Vladivostok", ["Vladivostok South"], PointSynonymApplyMode.SEARCH),
            _rule(PointSynonymLang.RU, "Москва", ["Moscow"], PointSynonymApplyMode.LOAD),
        ]
    )
    await sqlite_session.commit()

    rules = await load_search_synonyms(sqlite_session)

    assert [rule.origin for rule in rules] == ["Vladivostok"]


@pytest.mark.asyncio
async def test_point_synonyms_endpoint_returns_grouped_search_rules(sqlite_session: AsyncSession):
    sqlite_session.add_all(
        [
            _rule(PointSynonymLang.EN, "Vladivostok", ["Vladivostok South"], PointSynonymApplyMode.SEARCH),
            _rule(PointSynonymLang.EN, "Ussuriysk", [], PointSynonymApplyMode.LOAD),
            # A legacy/manual row the CRUD validators would reject today: the
            # endpoint strips the trailing port suffix like the merge does.
            _rule(
                PointSynonymLang.EN,
                "South (port)",
                ["", "Porthole (east)", "Porthole", "SOUTH"],
                PointSynonymApplyMode.SEARCH,
            ),
            # Origin is empty after port-stripping: dropped like _prepare_rule.
            _rule(PointSynonymLang.EN, "(port)", ["Porthole"], PointSynonymApplyMode.SEARCH),
        ]
    )
    await sqlite_session.commit()

    response = await point_synonyms(auth=AuthContext(), db_session=sqlite_session)

    assert sorted((item.model_dump(mode="json") for item in response), key=lambda item: item["origin"]) == [
        {"lang": "EN", "origin": "South", "synonyms": ["Porthole"]},
        {"lang": "EN", "origin": "Vladivostok", "synonyms": ["Vladivostok South"]},
    ]
