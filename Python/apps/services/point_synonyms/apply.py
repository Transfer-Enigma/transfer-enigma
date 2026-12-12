import json
import re

from pandas import DataFrame
from shared.models.lang import Lang
from shared.models.upoader_fields_config import UploaderFieldsConfig
from shared.orm.point_synonym import PointSynonymApplyMode, PointSynonymModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def point_columns(fields_config: UploaderFieldsConfig) -> dict[str, Lang | None]:
    """Sheet column -> rule language.

    Route columns hold both languages (None: detected per value); city/RU_city are known.
    """
    columns: dict[str, Lang | None] = {
        fields_config.start_point: None,
        fields_config.end_point: None,
        fields_config.dropp_off_point: None,
        "city": Lang.EN,
        "RU_city": Lang.RU,
    }
    return columns


async def load_search_synonyms(session: AsyncSession) -> list[PointSynonymModel]:
    result = await session.execute(
        select(PointSynonymModel).where(PointSynonymModel.apply_mode == PointSynonymApplyMode.SEARCH)
    )
    return list(result.scalars())


async def load_merge_synonyms(session: AsyncSession) -> list[tuple[Lang, str, list[str]]]:
    result = await session.execute(
        select(PointSynonymModel).where(
            PointSynonymModel.apply_mode == PointSynonymApplyMode.SEARCH_MERGE
        )
    )
    rules = []
    for row in result.scalars():
        synonyms = [
            synonym
            for synonym in json.loads(row.synonyms)
            if synonym and synonym.casefold() != row.origin.casefold()
        ]
        rules.append((row.lang, row.origin, synonyms))
    return rules


async def load_synonym_rules(session: AsyncSession) -> list[tuple[Lang, str, str]]:
    """LOAD rules as (lang, synonym, origin) triples.

    No order is imposed: the first whole-name match wins, so a synonym shared
    by two origins resolves to whichever row comes first.
    """
    result = await session.execute(
        select(PointSynonymModel).where(PointSynonymModel.apply_mode == PointSynonymApplyMode.LOAD)
    )
    rules = []
    for row in result.scalars():
        for synonym in json.loads(row.synonyms):
            if synonym and synonym.casefold() != row.origin.casefold():
                rules.append((row.lang, synonym, row.origin))
    return rules


_TRAILING_PORT_RE = re.compile(r"(\s*)\([^)]*\)\s*$")


def split_trailing_port(value: str) -> tuple[str, str, str]:
    """Split off a trailing bracketed group: "Name (Port)" -> ("Name", " ", "(Port)").

    Brackets elsewhere stay part of the name.
    """
    text = value.lstrip()
    match = _TRAILING_PORT_RE.search(text)
    if match is None:
        name = text.strip()
        return name, text[len(name):], ""
    raw_name = text[:match.start()]
    name = raw_name.strip()
    gap = match.group(1)
    suffix = text[match.start() + len(gap):]
    return name, gap, suffix


def _detect_value_lang(value: str) -> Lang | None:
    name, _gap, _suffix = split_trailing_port(value)
    cyrillic = sum(1 for char in name if "\u0400" <= char <= "\u04FF")
    latin = sum(1 for char in name if char.isascii() and char.isalpha())
    if not cyrillic and not latin:
        return None
    return Lang.RU if cyrillic > latin else Lang.EN


def apply_synonym_rules(value: object, rules: list[tuple[str, str]]) -> object:
    """Replace a whole point name (without its trailing bracketed suffix) with its origin."""
    if not isinstance(value, str):
        return value
    name, gap, suffix = split_trailing_port(value)
    key = name.casefold()
    for synonym, origin in rules:
        if synonym.casefold() == key:
            return f"{origin}{gap}{suffix}"
    return value


def _group_rules_by_lang(
    rules: list[tuple[Lang, str, str]],
) -> dict[Lang, list[tuple[str, str]]]:
    grouped: dict[Lang, list[tuple[str, str]]] = {}
    for lang, synonym, origin in rules:
        grouped.setdefault(lang, []).append((synonym, origin))
    return grouped


def _apply_rules(
    value: object, language: Lang | None, by_lang: dict[Lang, list[tuple[str, str]]]
) -> object:
    if not isinstance(value, str):
        return value
    if language is None:
        language = _detect_value_lang(value)
    if language is None:
        return value
    return apply_synonym_rules(value, by_lang.get(language, []))


def apply_point_synonyms(
    frame: DataFrame, rules: list[tuple[Lang, str, str]], columns: dict[str, Lang | None]
) -> DataFrame:
    by_lang = _group_rules_by_lang(rules)
    for column, language in columns.items():
        if column not in frame.columns:
            continue
        frame[column] = frame[column].map(
            lambda value, lang=language, grouped=by_lang: _apply_rules(value, lang, grouped)
        )
    return frame
