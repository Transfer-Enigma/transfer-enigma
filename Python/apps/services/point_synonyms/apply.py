import json
import re

from pandas import DataFrame
from shared.models.upoader_fields_config import UploaderFieldsConfig
from shared.orm.point_synonym import PointSynonymApplyMode, PointSynonymModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def point_columns(fields_config: UploaderFieldsConfig) -> dict[str, str | None]:
    """Map the point columns of a sheet to the language of the names stored in them.

    Route point columns hold names in both languages, so they get ``None`` and their
    language is detected per value by its letters; ``city``/``RU_city`` are known.
    """
    columns: dict[str, str | None] = {
        fields_config.start_point: None,
        fields_config.end_point: None,
        fields_config.dropp_off_point: None,
        "city": "EN",
        "RU_city": "RU",
    }
    return columns


async def load_search_synonyms(session: AsyncSession) -> list[PointSynonymModel]:
    """Return SEARCH-mode rules used by the user frontend point filter.

    No ordering is imposed: consumers group the rows by language and match
    any entry, so the response order carries no meaning.
    """
    result = await session.execute(
        select(PointSynonymModel).where(PointSynonymModel.apply_mode == PointSynonymApplyMode.SEARCH)
    )
    return list(result.scalars())


async def load_merge_synonyms(session: AsyncSession) -> list[tuple[str, str, list[str]]]:
    """Return ``(lang, origin, synonyms)`` triples for SEARCH_MERGE rules.

    No ordering is imposed here: ``merge_synonym_points`` re-sorts the rules
    by ``(lang, origin)`` in Python, so the fold resolves the same way
    regardless of the database row order (enum columns order differently per
    database). Empty synonyms and synonyms equal to the origin are dropped
    (they can never add a new name).
    """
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
        rules.append((row.lang.value, row.origin, synonyms))
    return rules


async def load_synonym_rules(session: AsyncSession) -> list[tuple[str, str, str]]:
    """Return ``(lang, synonym, origin)`` triples for LOAD-mode rules.

    No ordering is imposed: the first whole-name match wins during import, so
    a synonym shared by two origins resolves to whichever row the database
    returns first. Such a shared synonym is an admin-side collision — the
    import stays consistent either way.
    """
    result = await session.execute(
        select(PointSynonymModel).where(PointSynonymModel.apply_mode == PointSynonymApplyMode.LOAD)
    )
    rules = []
    for row in result.scalars():
        for synonym in json.loads(row.synonyms):
            if synonym and synonym.casefold() != row.origin.casefold():
                rules.append((row.lang.value, synonym, row.origin))
    return rules


_TRAILING_PORT_RE = re.compile(r"(\s*)\([^)]*\)\s*$")


def split_trailing_port(value: str) -> tuple[str, str, str]:
    """Split ``"Vladivostok South (East Port)"`` into ``("Vladivostok South", " ", "(East Port)")``.

    This is the single definition of the port suffix for point names: a
    bracketed group at the very end of the value. Brackets anywhere else are
    part of the name. ``services.points.group._extract_port_from_name``
    delegates here, so LOAD import, grouping and the SEARCH_MERGE fold all
    cut the suffix the same way. Without a trailing group the whole cell is
    the name and the gap/suffix are empty (gap keeps any trailing spaces).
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


def _detect_value_lang(value: str) -> str | None:
    """Detect the language of a point name by its letters, ignoring the ``(port)`` suffix.

    Mostly Cyrillic → ``"RU"``, mostly Latin → ``"EN"``, no letters → ``None``.
    The user frontend's ``detectLang`` is the typing-time counterpart for
    in-progress search text (it stops at any bracket, including ``[``);
    values here are complete cells, so only the trailing suffix is ignored.
    """
    name, _gap, _suffix = split_trailing_port(value)
    cyrillic = sum(1 for char in name if "\u0400" <= char <= "\u04FF")
    latin = sum(1 for char in name if char.isascii() and char.isalpha())
    if not cyrillic and not latin:
        return None
    return "RU" if cyrillic > latin else "EN"


def apply_synonym_rules(value: object, rules: list[tuple[str, str]]) -> object:
    """Replace a full point name with its canonical origin, keeping the trailing ``(port)`` suffix.

    Only the name itself (the cell without its trailing bracketed suffix) is
    compared, so a rule can never rewrite part of a point name.
    """
    if not isinstance(value, str):
        return value
    name, gap, suffix = split_trailing_port(value)
    key = name.casefold()
    for synonym, origin in rules:
        if synonym.casefold() == key:
            return f"{origin}{gap}{suffix}"
    return value


def _group_rules_by_lang(rules: list[tuple[str, str, str]]) -> dict[str, list[tuple[str, str]]]:
    """Index LOAD rules by their language once, so a column never re-filters the whole list."""
    grouped: dict[str, list[tuple[str, str]]] = {}
    for lang, synonym, origin in rules:
        grouped.setdefault(lang, []).append((synonym, origin))
    return grouped


def _apply_rules(
    value: object, language: str | None, by_lang: dict[str, list[tuple[str, str]]]
) -> object:
    """Apply the rules of one column language; ``None`` detects it from the value letters."""
    if not isinstance(value, str):
        return value
    if language is None:
        language = _detect_value_lang(value)
    if language is None:
        return value  # no letters to detect a language from — no rules apply
    return apply_synonym_rules(value, by_lang.get(language, []))


def apply_point_synonyms(
    frame: DataFrame, rules: list[tuple[str, str, str]], columns: dict[str, str | None]
) -> DataFrame:
    by_lang = _group_rules_by_lang(rules)
    for column, language in columns.items():
        if column not in frame.columns:
            continue
        frame[column] = frame[column].map(
            lambda value, lang=language, grouped=by_lang: _apply_rules(value, lang, grouped)
        )
    return frame
