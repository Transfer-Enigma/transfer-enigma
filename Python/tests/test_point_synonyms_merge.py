import datetime
import json
from unittest.mock import AsyncMock, patch

import pytest
from entrypoints.user.api.v3.points.get import (
    departure_points,
    destination_points,
    truck_departure_points,
    truck_destination_points,
)
from entrypoints.user.dependencies.auth_context import AuthContext
from entrypoints.user.schemas.get_points_responses import MergedPointsDataResponse
from services.point_synonyms.apply import load_merge_synonyms
from services.points.merge import _prepare_rule, merge_synonym_points
from shared.models.group_points import (
    Company,
    GroupedPointWithPort,
    GroupedPort,
    PortTranslation,
    Translation,
)
from shared.orm.point_synonym import PointSynonymApplyMode, PointSynonymLang, PointSynonymModel
from shared.orm.route import RouteType
from sqlalchemy.ext.asyncio import AsyncSession

from .factories import CompanyFactory, PointFactory, RouteFactory


def _rule(lang: PointSynonymLang, origin: str, synonyms: list[str], mode: PointSynonymApplyMode) -> PointSynonymModel:
    return PointSynonymModel(
        lang=lang,
        origin=origin,
        synonyms=json.dumps(synonyms, ensure_ascii=False),
        apply_mode=mode,
    )


def _point(
    ru_name: str,
    *,
    en_name: str | None = None,
    ids: tuple[int, ...] = (),
    external_ids: tuple[str, ...] = (),
    companies: tuple[Company, ...] = (),
    ports: tuple[GroupedPort, ...] = (),
) -> GroupedPointWithPort:
    translates: dict[str, Translation] = {"ru": Translation(name=ru_name, country="Китай")}
    if en_name is not None:
        translates["en"] = Translation(name=en_name, country="China")
    return GroupedPointWithPort(
        ids=set(ids),
        external_ids=set(external_ids),
        companies=list(companies),
        translates=translates,
        ports=list(ports),
    )


def test_merge_folds_origin_and_synonym_variants_into_one_point():
    origin = _point("Нингбо", en_name="Ningbo", ids=(1,))
    variant = _point("Нинбо", en_name="Ninbo", ids=(2,), companies=(Company(id=7, name="Co"),))
    port = GroupedPort(
        ids={3},
        translates={"ru": PortTranslation(name="Восточный порт")},
    )
    port_variant = _point("Нинбо (Восточный порт)", ids=(3,), ports=(port,))

    merged = merge_synonym_points([origin, variant, port_variant], [("RU", "Нингбо", ["Нинбо"])])

    assert len(merged) == 1
    point = merged[0]
    assert point.translates["ru"].name == "Нингбо"
    assert point.translates["en"].name == "Ningbo"  # the canonical point keeps its own translations
    assert point.ids == {1, 2, 3}
    assert [company.name for company in point.companies] == ["Co"]
    assert len(point.ports) == 1
    assert point.origin == {"RU": "Нингбо"}
    assert point.synonyms == {"RU": ["Нинбо"]}


def test_merge_renames_a_point_when_the_origin_is_absent():
    variant = _point("Нинбо", ids=(5,))

    merged = merge_synonym_points([variant], [("RU", "Нингбо", ["Нинбо"])])

    assert len(merged) == 1
    assert merged[0].translates["ru"].name == "Нингбо"
    assert merged[0].origin == {"RU": "Нингбо"}
    assert merged[0].synonyms == {"RU": ["Нинбо"]}


def test_merge_keeps_the_port_suffix_when_renaming():
    variant = _point("Нинбо (Восточный порт)", ids=(5,))

    merged = merge_synonym_points([variant], [("RU", "Нингбо", ["Нинбо"])])

    assert merged[0].translates["ru"].name == "Нингбо (Восточный порт)"
    assert merged[0].synonyms == {"RU": ["Нинбо"]}


def test_merge_folds_internal_and_external_ids_together():
    external = _point("Нингбо", external_ids=("9001",))
    internal = _point("Нинбо", ids=(2,))

    merged = merge_synonym_points([external, internal], [("RU", "Нингбо", ["Нинбо"])])

    assert len(merged) == 1
    assert merged[0].ids == {2}
    assert merged[0].external_ids == {"9001"}


def test_merge_prefers_the_origin_point_as_the_result():
    variant = _point("Нинбо", en_name="Ninbo", ids=(2,))
    origin = _point("Нингбо", en_name="Ningbo", ids=(1,))

    merged = merge_synonym_points([variant, origin], [("RU", "Нингбо", ["Нинбо"])])

    assert len(merged) == 1
    assert merged[0].translates["ru"].name == "Нингбо"
    assert merged[0].translates["en"].name == "Ningbo"  # not the variant's "Ninbo"
    assert merged[0].ids == {1, 2}


def test_merge_renames_only_the_rule_language():
    point = _point("Нинбо", en_name="Ninbo", ids=(1,))

    merged = merge_synonym_points([point], [("RU", "Нингбо", ["Нинбо"])])

    assert merged[0].translates["ru"].name == "Нингбо"
    assert merged[0].translates["en"].name == "Ninbo"


def test_merge_folds_by_english_names():
    origin = _point("Нино", en_name="Ningbo", ids=(1,))
    variant = _point("Нино二", en_name="Ninbo", ids=(2,))

    merged = merge_synonym_points([origin, variant], [("EN", "Ningbo", ["Ninbo"])])

    assert len(merged) == 1
    assert merged[0].translates["en"].name == "Ningbo"
    assert merged[0].translates["ru"].name == "Нино"  # the canonical point's own translation
    assert merged[0].synonyms == {"EN": ["Ninbo"]}


def test_merge_skips_rules_without_a_matching_translation():
    point = _point("Нинбо", ids=(1,))

    merged = merge_synonym_points([point], [("EN", "Ningbo", ["Ninbo"])])

    assert merged[0].translates["ru"].name == "Нинбо"
    assert merged[0].origin == {}
    assert merged[0].synonyms == {}


def test_merge_without_rules_returns_the_points_unchanged():
    points = [_point("Нинбо", ids=(1,))]

    assert merge_synonym_points(points, []) == points


def test_merge_leaves_unmatched_points_alone():
    points = [_point("Москва", ids=(1,)), _point("Нинбо", ids=(2,))]

    merged = merge_synonym_points(points, [("RU", "Нингбо", ["Нинбо"])])

    assert len(merged) == 2
    assert merged[0].synonyms == {}
    assert merged[1].translates["ru"].name == "Нингбо"
    assert merged[1].synonyms == {"RU": ["Нинбо"]}


def test_merge_renames_both_languages_of_a_point_claimed_by_two_rules():
    point = _point("Нинбо", en_name="Ninbo", ids=(1,))

    merged = merge_synonym_points(
        [point],
        [
            ("EN", "Ningbo", ["Ninbo"]),
            ("RU", "Нингбо", ["Нинбо"]),
        ],
    )

    assert len(merged) == 1
    assert merged[0].translates["ru"].name == "Нингбо"
    assert merged[0].translates["en"].name == "Ningbo"
    assert merged[0].origin == {"EN": "Ningbo", "RU": "Нингбо"}
    assert merged[0].synonyms == {"EN": ["Ninbo"], "RU": ["Нинбо"]}


def test_merge_folds_across_languages_through_a_shared_origin():
    ru_only = _point("Нинбо", ids=(1,))
    en_only = _point("Нино", en_name="Ninbo", ids=(2,))
    both = _point("Нингбо", en_name="Ningbo", ids=(3,))

    merged = merge_synonym_points(
        [ru_only, en_only, both],
        [
            ("RU", "Нингбо", ["Нинбо"]),
            ("EN", "Ningbo", ["Ninbo"]),
        ],
    )

    # The RU rule joins ru_only~both, the EN rule en_only~both: one component.
    assert len(merged) == 1
    point = merged[0]
    assert point.ids == {1, 2, 3}
    assert point.translates["ru"].name == "Нингбо"
    assert point.translates["en"].name == "Ningbo"
    assert point.origin == {"EN": "Ningbo", "RU": "Нингбо"}
    assert point.synonyms == {"EN": ["Ninbo"], "RU": ["Нинбо"]}


def test_merge_resolves_two_origins_of_one_language_to_the_first_rule():
    variant = _point("Нинбо", ids=(1,))
    other = _point("Новороссийск", ids=(2,))

    merged = merge_synonym_points(
        [variant, other],
        [
            ("RU", "Новороссийск", ["Нинбо"]),
            ("RU", "Нингбо", ["Нинбо"]),
        ],
    )

    assert len(merged) == 1
    point = merged[0]
    assert point.ids == {1, 2}
    # Rules sort as Нингбо < Новороссийск: the first one owns the rename...
    assert point.translates["ru"].name == "Нингбо"
    assert point.origin == {"RU": "Нингбо"}
    # ...while the losing origin stays searchable as one more synonym.
    assert point.synonyms == {"RU": ["Нинбо", "Новороссийск"]}


def test_merge_borrows_a_missing_language_from_a_variant():
    origin = _point("Нингбо", ids=(1,))  # no English translation of its own
    variant = _point("Нинбо", en_name="Ninbo", ids=(2,))

    merged = merge_synonym_points(
        [origin, variant],
        [
            ("EN", "Ningbo", ["Ninbo"]),
            ("RU", "Нингбо", ["Нинбо"]),
        ],
    )

    assert len(merged) == 1
    point = merged[0]
    assert point.ids == {1, 2}
    assert point.translates["ru"].name == "Нингбо"
    assert point.translates["en"].name == "Ningbo"  # borrowed from the variant and renamed
    assert point.origin == {"EN": "Ningbo", "RU": "Нингбо"}
    assert point.synonyms == {"EN": ["Ninbo"], "RU": ["Нинбо"]}


def test_merge_is_independent_of_the_rule_order():
    rules = [
        ("EN", "Ningbo", ["Ninbo"]),
        ("RU", "Нингбо", ["Нинбо"]),
    ]

    forward = merge_synonym_points([_point("Нинбо", en_name="Ninbo", ids=(1,))], rules)
    backward = merge_synonym_points([_point("Нинбо", en_name="Ninbo", ids=(1,))], list(reversed(rules)))

    assert forward == backward


def test_merge_processes_independent_components_separately():
    points = [_point("Нинбо", ids=(1,)), _point("Одесса", ids=(2,)), _point("Одеса", ids=(3,))]

    merged = merge_synonym_points(
        points,
        [
            ("RU", "Одесса", ["Одеса"]),
            ("RU", "Нингбо", ["Нинбо"]),
        ],
    )

    # Two rules that share no point stay two results, in the input order.
    assert len(merged) == 2
    assert merged[0].translates["ru"].name == "Нингбо"
    assert merged[0].ids == {1}
    assert merged[0].synonyms == {"RU": ["Нинбо"]}
    assert merged[1].translates["ru"].name == "Одесса"
    assert merged[1].ids == {2, 3}
    assert merged[1].synonyms == {"RU": ["Одеса"]}


def test_prepare_rule_drops_a_rule_without_an_origin():
    assert _prepare_rule(("RU", "", ["Нинбо"])) is None


def test_prepare_rule_strips_port_suffixes_and_drops_useless_synonyms():
    lang, origin, synonyms = _prepare_rule(
        ("RU", "Нингбо", ["Нинбо (Восточный порт)", "Нинбо", "", "Нингбо"])
    )

    assert (lang, origin) == ("RU", "Нингбо")
    assert synonyms == ["Нинбо"]  # port suffix stripped, duplicates and the origin dropped


def test_merge_deduplicates_companies_and_ports():
    port = GroupedPort(ids={3}, translates={"ru": PortTranslation(name="Восточный порт")})
    origin = _point("Нингбо", ids=(1,), companies=(Company(id=7, name="Co"),), ports=(port,))
    variant = _point("Нинбо", ids=(2,), companies=(Company(id=7, name="Co"),), ports=(port,))

    merged = merge_synonym_points([origin, variant], [("RU", "Нингбо", ["Нинбо"])])

    assert len(merged) == 1
    assert [company.id for company in merged[0].companies] == [7]  # one entry per company id
    assert len(merged[0].ports) == 1


@pytest.mark.asyncio
async def test_load_merge_synonyms_returns_only_merge_rules(sqlite_session: AsyncSession):
    sqlite_session.add_all(
        [
            _rule(PointSynonymLang.RU, "Нингбо", ["Нинбо"], PointSynonymApplyMode.SEARCH_MERGE),
            _rule(PointSynonymLang.EN, "Vladivostok", ["Vladivostok South"], PointSynonymApplyMode.SEARCH),
            _rule(PointSynonymLang.RU, "Москва", ["Moscow"], PointSynonymApplyMode.LOAD),
        ]
    )
    await sqlite_session.commit()

    rules = await load_merge_synonyms(sqlite_session)

    assert rules == [("RU", "Нингбо", ["Нинбо"])]


@pytest.mark.asyncio
async def test_load_merge_synonyms_drops_empty_and_origin_synonyms(sqlite_session: AsyncSession):
    sqlite_session.add_all(
        [
            _rule(
                PointSynonymLang.RU,
                "Нингбо",
                ["", "Нингбо", "Нинбо"],
                PointSynonymApplyMode.SEARCH_MERGE,
            ),
            _rule(
                PointSynonymLang.EN,
                "Ningbo",
                ["Ningbo", "Ninbo"],
                PointSynonymApplyMode.SEARCH_MERGE,
            ),
        ]
    )
    await sqlite_session.commit()

    rules = await load_merge_synonyms(sqlite_session)

    # The loader imposes no row order; merge_synonym_points re-sorts.
    assert sorted(rules) == [("EN", "Ningbo", ["Ninbo"]), ("RU", "Нингбо", ["Нинбо"])]


@pytest.mark.asyncio
async def test_v3_departures_fold_internal_and_fesco_points(sqlite_db):
    effective_to = datetime.date(2025, 12, 31)
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="PointCo")
        start = PointFactory(RU_city="Нинбо", city="Ningbo", RU_country="Китай", country="China")
        end = PointFactory(RU_city="ДругойГород", city="OtherCity", RU_country="Китай", country="China")
        session.add_all([company, start, end])
        await session.flush()
        session.add(
            RouteFactory(
                company_id=company.id,
                start_point_id=start.id,
                end_point_id=end.id,
                type=RouteType.RAIL,
            )
        )
        session.add(
            _rule(
                PointSynonymLang.RU,
                "Нингбо",
                ["Нинбо"],
                PointSynonymApplyMode.SEARCH_MERGE,
            )
        )
        await session.commit()

    fesco_point = {
        "id": 9001,
        "name": "Нингбо",
        "country": "Китай",
        "nameLatin": "Ningbo",
        "countryLatin": "China",
    }
    with (
        patch("data.internal.aggregators.points.get_database", return_value=sqlite_db),
        # The fold opens its own short-lived session through get_database().
        patch("entrypoints.user.api.v3.points.get.get_database", return_value=sqlite_db),
        patch(
            "entrypoints.user.api.v2.points.get.get_setting_cached",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch(
            "entrypoints.user.api.v2.points.get.api_client.get_departure_points_by_date",
            new_callable=AsyncMock,
            return_value=[fesco_point],
        ),
    ):
        payload = await departure_points(date=effective_to, auth=AuthContext())

    assert payload["errors"] == []
    data = payload["data"]
    assert len(data) == 1  # the internal and the FESCO point folded into one result
    point = data[0]
    assert point.translates["ru"].name == "Нингбо"
    assert point.synonyms == {"RU": ["Нинбо"]}
    assert point.ids == {start.id}
    assert point.external_ids == {"9001"}
    assert {item.name for item in point.companies} == {"FESCO", "PointCo"}

    serialized = MergedPointsDataResponse.model_validate(payload).model_dump(mode="json")
    assert serialized["data"][0]["origin"] == {"RU": "Нингбо"}
    assert serialized["data"][0]["synonyms"] == {"RU": ["Нинбо"]}


@pytest.mark.asyncio
async def test_v3_destinations_fold_internal_and_fesco_points(sqlite_db):
    effective_to = datetime.date(2025, 12, 31)
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="PointCo")
        end = PointFactory(RU_city="Нинбо", city="Ningbo", RU_country="Китай", country="China")
        session.add_all([company, end])
        await session.flush()
        session.add(
            _rule(
                PointSynonymLang.RU,
                "Нингбо",
                ["Нинбо"],
                PointSynonymApplyMode.SEARCH_MERGE,
            )
        )
        await session.commit()

    fesco_point = {
        "id": 9002,
        "name": "Нингбо",
        "country": "Китай",
        "nameLatin": "Ningbo",
        "countryLatin": "China",
    }
    with (
        patch("entrypoints.user.api.v3.points.get.get_database", return_value=sqlite_db),
        patch(
            "entrypoints.user.api.v2.points.get.get_setting_cached",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch(
            "entrypoints.user.api.v2.points.get.aggregators.get_destination_points",
            new_callable=AsyncMock,
            return_value=[(end, company)],
        ),
        patch(
            "entrypoints.user.api.v2.points.get.api_client.get_destination_points_by_date",
            new_callable=AsyncMock,
            return_value=[fesco_point],
        ),
    ):
        payload = await destination_points(
            date=effective_to, departure_point_ids=([], ["9001"]), auth=AuthContext()
        )

    assert payload["errors"] == []
    assert len(payload["data"]) == 1  # the internal and the FESCO point folded into one result
    point = payload["data"][0]
    assert point.translates["ru"].name == "Нингбо"
    assert point.synonyms == {"RU": ["Нинбо"]}
    assert point.ids == {end.id}
    assert point.external_ids == {"9002"}


@pytest.mark.asyncio
async def test_v3_truck_departures_rename_a_variant_point(sqlite_db):
    effective_to = datetime.date(2025, 12, 31)
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="PointCo")
        start = PointFactory(RU_city="Нинбо", city="Ninbo", RU_country="Китай", country="China")
        session.add_all([company, start])
        await session.flush()
        session.add(
            _rule(
                PointSynonymLang.RU,
                "Нингбо",
                ["Нинбо"],
                PointSynonymApplyMode.SEARCH_MERGE,
            )
        )
        await session.commit()

    with (
        patch("entrypoints.user.api.v3.points.get.get_database", return_value=sqlite_db),
        patch(
            "entrypoints.user.api.v2.points.get.get_setting_cached",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch(
            "entrypoints.user.api.v2.points.get.aggregators.get_truck_departure_points",
            new_callable=AsyncMock,
            return_value=[(start, company)],
        ),
    ):
        payload = await truck_departure_points(date=effective_to, auth=AuthContext())

    assert payload["errors"] == []
    assert len(payload["data"]) == 1
    point = payload["data"][0]
    assert point.translates["ru"].name == "Нингбо"
    assert point.translates["en"].name == "Ninbo"
    assert point.origin == {"RU": "Нингбо"}
    assert point.synonyms == {"RU": ["Нинбо"]}


@pytest.mark.asyncio
async def test_v3_truck_destinations_rename_a_variant_point(sqlite_db):
    effective_to = datetime.date(2025, 12, 31)
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="PointCo")
        end = PointFactory(RU_city="Нинбо", city="Ninbo", RU_country="Китай", country="China")
        session.add_all([company, end])
        await session.flush()
        session.add(
            _rule(
                PointSynonymLang.RU,
                "Нингбо",
                ["Нинбо"],
                PointSynonymApplyMode.SEARCH_MERGE,
            )
        )
        await session.commit()

    with (
        patch("entrypoints.user.api.v3.points.get.get_database", return_value=sqlite_db),
        patch(
            "entrypoints.user.api.v2.points.get.get_setting_cached",
            new_callable=AsyncMock,
            return_value=None,
        ),
        patch(
            "entrypoints.user.api.v2.points.get.aggregators.get_truck_destination_points",
            new_callable=AsyncMock,
            return_value=[(end, company)],
        ),
    ):
        payload = await truck_destination_points(date=effective_to, auth=AuthContext())

    assert payload["errors"] == []
    assert len(payload["data"]) == 1
    point = payload["data"][0]
    assert point.translates["ru"].name == "Нингбо"
    assert point.origin == {"RU": "Нингбо"}
    assert point.synonyms == {"RU": ["Нинбо"]}


def test_merge_unions_companies_of_duplicate_ports():
    origin_port = GroupedPort(
        ids={3},
        translates={"ru": PortTranslation(name="Восточный порт")},
        companies=[Company(id=7, name="Co")],
    )
    variant_port = GroupedPort(
        ids={3},
        translates={
            "ru": PortTranslation(name="Восточный порт"),
            "en": PortTranslation(name="East Port"),
        },
        companies=[Company(id=8, name="Other")],
    )
    origin = _point("Нингбо", ids=(1,), ports=(origin_port,))
    variant = _point("Нинбо", ids=(2,), ports=(variant_port,))

    merged = merge_synonym_points([origin, variant], [("RU", "Нингбо", ["Нинбо"])])

    assert len(merged) == 1
    assert len(merged[0].ports) == 1
    # The duplicate port is dropped, but its company is unioned into the kept one.
    assert {company.id for company in merged[0].ports[0].companies} == {7, 8}
    # A translation language only the duplicate carried is kept too.
    assert merged[0].ports[0].translates["en"].name == "East Port"


def test_merge_leaves_the_absorbed_variant_unchanged():
    origin = _point("Нингбо", ids=(1,))
    variant = _point("Нинбо", en_name="Ninbo", ids=(2,))

    merged = merge_synonym_points([origin, variant], [("RU", "Нингбо", ["Нинбо"])])

    assert merged[0] is origin  # the canonical point is mutated in place
    assert variant.translates["ru"].name == "Нинбо"
    assert variant.translates["en"].name == "Ninbo"
    assert variant.ids == {2}
    assert variant.origin == {}
    assert variant.synonyms == {}
