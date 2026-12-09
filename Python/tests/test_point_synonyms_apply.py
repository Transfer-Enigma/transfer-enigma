import json

import pandas as pd
import pytest
from services.point_synonyms.apply import (
    apply_point_synonyms,
    apply_synonym_rules,
    load_synonym_rules,
    point_columns,
    split_trailing_port,
)
from shared.models.lang import Lang
from shared.models.upoader_fields_config import UploaderFieldsConfig
from shared.orm.point_synonym import PointSynonymApplyMode, PointSynonymModel
from sqlalchemy.ext.asyncio import AsyncSession


def test_split_trailing_port_cuts_only_the_trailing_group():
    assert split_trailing_port("Vladivostok South (East Port)") == ("Vladivostok South", " ", "(East Port)")
    assert split_trailing_port("Name (a) (b)") == ("Name (a)", " ", "(b)")
    assert split_trailing_port("Foo (Bar) Baz (Port)") == ("Foo (Bar) Baz", " ", "(Port)")
    assert split_trailing_port("Vladivostok") == ("Vladivostok", "", "")
    assert split_trailing_port("Vladivostok (South) Terminal") == ("Vladivostok (South) Terminal", "", "")
    assert split_trailing_port("(port)") == ("", "", "(port)")
    assert split_trailing_port("Name ()") == ("Name", " ", "()")
    assert split_trailing_port("") == ("", "", "")
    assert split_trailing_port("  Name  (Port)  ") == ("Name", "  ", "(Port)  ")
    assert split_trailing_port("Name   ") == ("Name", "   ", "")


def test_synonym_replaces_whole_name_case_insensitively_and_keeps_suffix():
    rules = [("Vladivostok South", "Vladivostok")]
    assert apply_synonym_rules("VLADIVOSTOK SOUTH (Port)", rules) == "Vladivostok (Port)"
    assert apply_synonym_rules("VLADIVOSTOK SOUTH", rules) == "Vladivostok"


def test_synonym_never_replaces_part_of_a_point_name():
    rules = [("Vladivostok South", "Vladivostok")]
    assert apply_synonym_rules("NewVladivostok Southport", rules) == "NewVladivostok Southport"
    assert apply_synonym_rules("Vladivostok South Terminal", rules) == "Vladivostok South Terminal"
    assert apply_synonym_rules("Vladivostok", [("Vladivostok", "Владивосток")]) == "Владивосток"
    assert apply_synonym_rules("Vladivostok South", [("Vladivostok", "Владивосток")]) == "Vladivostok South"
    assert apply_synonym_rules("Vladivostok (South) Terminal", [("Vladivostok", "Владивосток")]) == (
        "Vladivostok (South) Terminal"
    )


def test_synonym_without_brackets_replaces_whole_cell():
    assert apply_synonym_rules("Владивосток-Южный", [("Владивосток-Южный", "Владивосток")]) == "Владивосток"


def test_point_columns_knows_city_languages_and_marks_route_columns_auto():
    config = UploaderFieldsConfig.model_construct(
        start_point="Departure", end_point="Arrival", dropp_off_point="Drop-off"
    )
    assert point_columns(config) == {
        "Departure": None,
        "Arrival": None,
        "Drop-off": None,
        "city": "EN",
        "RU_city": "RU",
    }


def test_point_synonyms_apply_to_matching_language_columns_and_keep_terminals():
    frame = pd.DataFrame({"city": ["Vladivostok South (East Port)"], "RU_city": ["Владивосток-Южный (Восточный)"]})
    rules = [
        ("EN", "Vladivostok South", "Vladivostok"),
        ("RU", "Владивосток-Южный", "Владивосток"),
    ]
    result = apply_point_synonyms(frame, rules, {"city": "EN", "RU_city": "RU"})
    assert result.loc[0, "city"] == "Vladivostok (East Port)"
    assert result.loc[0, "RU_city"] == "Владивосток (Восточный)"


def test_point_synonyms_ignore_rules_of_other_language():
    frame = pd.DataFrame({"city": ["Vladivostok South"], "RU_city": ["Vladivostok South"]})
    rules = [("RU", "Vladivostok South", "Владивосток")]
    result = apply_point_synonyms(frame, rules, {"city": "EN", "RU_city": "RU"})
    assert result.loc[0, "city"] == "Vladivostok South"
    assert result.loc[0, "RU_city"] == "Владивосток"


def test_auto_column_detects_language_from_value_letters():
    frame = pd.DataFrame({"start_point": ["Vladivostok", "Владивосток"]})
    rules = [
        ("EN", "Vladivostok", "Vlad"),
        ("RU", "Владивосток", "Влад"),
    ]
    result = apply_point_synonyms(frame, rules, {"start_point": None})
    assert result.loc[0, "start_point"] == "Vlad"
    assert result.loc[1, "start_point"] == "Влад"


def test_auto_column_never_applies_rules_of_the_other_language():
    frame = pd.DataFrame({"start_point": ["Владивосток", "Vladivostok"]})
    rules = [
        ("EN", "Владивосток", "WRONG-EN"),
        ("RU", "Vladivostok", "WRONG-RU"),
    ]
    result = apply_point_synonyms(frame, rules, {"start_point": None})
    assert result.loc[0, "start_point"] == "Владивосток"
    assert result.loc[1, "start_point"] == "Vladivostok"


def test_auto_column_detection_ignores_the_bracketed_suffix():
    frame = pd.DataFrame({"start_point": ["Vladivostok (Восточный порт)", "Владивосток (South Port)"]})
    rules = [
        ("EN", "Vladivostok", "Vlad"),
        ("RU", "Владивосток", "Влад"),
    ]
    result = apply_point_synonyms(frame, rules, {"start_point": None})
    assert result.loc[0, "start_point"] == "Vlad (Восточный порт)"
    assert result.loc[1, "start_point"] == "Влад (South Port)"


def test_auto_column_keeps_values_without_letters():
    frame = pd.DataFrame({"start_point": ["123"]})
    rules = [("EN", "123", "Port")]
    result = apply_point_synonyms(frame, rules, {"start_point": None})
    assert result.loc[0, "start_point"] == "123"


def test_apply_point_synonyms_passes_through_missing_and_non_string_cells():
    frame = pd.DataFrame({"start_point": ["Vladivostok", float("nan"), None, 42, "Владивосток", ""]})
    rules = [
        ("EN", "Vladivostok", "Port"),
        ("RU", "Владивосток", "Порт"),
    ]
    result = apply_point_synonyms(frame, rules, {"start_point": None})
    assert result.loc[0, "start_point"] == "Port"
    assert pd.isna(result.loc[1, "start_point"])
    assert pd.isna(result.loc[2, "start_point"])
    assert result.loc[3, "start_point"] == 42
    assert result.loc[4, "start_point"] == "Порт"
    assert result.loc[5, "start_point"] == ""


def _rule(lang: Lang, origin: str, synonyms: list[str], mode: PointSynonymApplyMode) -> PointSynonymModel:
    return PointSynonymModel(
        lang=lang,
        origin=origin,
        synonyms=json.dumps(synonyms, ensure_ascii=False),
        apply_mode=mode,
    )


@pytest.mark.asyncio
async def test_load_synonym_rules_returns_only_load_rules(sqlite_session: AsyncSession):
    sqlite_session.add_all(
        [
            _rule(Lang.EN, "Vladivostok", ["Vladivostok South"], PointSynonymApplyMode.LOAD),
            _rule(Lang.EN, "Ussuriysk", ["Ussuriysk South"], PointSynonymApplyMode.LOAD),
            _rule(Lang.RU, "Москва", ["Moscow"], PointSynonymApplyMode.LOAD),
            _rule(Lang.RU, "Казань", ["Kazan"], PointSynonymApplyMode.SEARCH),
        ]
    )
    await sqlite_session.commit()

    rules = await load_synonym_rules(sqlite_session)

    # No row order is promised, so compare triples order-insensitively.
    assert sorted(rules) == [
        ("EN", "Ussuriysk South", "Ussuriysk"),
        ("EN", "Vladivostok South", "Vladivostok"),
        ("RU", "Moscow", "Москва"),
    ]


@pytest.mark.asyncio
async def test_load_synonym_rules_skips_empty_synonyms_and_synonyms_equal_to_origin(sqlite_session: AsyncSession):
    sqlite_session.add_all(
        [
            _rule(
                Lang.EN,
                "Vladivostok",
                ["", "Vladivostok", "VLADIVOSTOK", "Vladivostok South"],
                PointSynonymApplyMode.LOAD,
            ),
        ]
    )
    await sqlite_session.commit()

    rules = await load_synonym_rules(sqlite_session)

    assert rules == [("EN", "Vladivostok South", "Vladivostok")]
