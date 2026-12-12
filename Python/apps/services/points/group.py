from collections.abc import Mapping
from typing import Any

from services.point_synonyms.apply import split_trailing_port
from shared.models.group_points import (
    Company,
    GroupedPoint,
    GroupedPointWithPort,
    GroupedPort,
    PortTranslation,
    RawPoint,
    Translation,
    id_type,
    port_translations_map_type,
    translations_map_type,
)


def _extract_port_from_name(name: str) -> tuple[str, str | None]:
    """Extracts port name from parentheses at the end of the string.

    Delegates to ``split_trailing_port`` so grouping, LOAD import and the
    SEARCH_MERGE fold share one definition of the port suffix.
    """
    plain, _gap, suffix = split_trailing_port(name)
    if not suffix:
        # Plain is the stripped name (split_trailing_port drops surrounding
        # whitespace), matching how the SEARCH endpoint exposes legacy rows.
        return plain, None
    return plain, suffix.rstrip()[1:-1].strip()


def _extract_ports_from_all_translates(point: GroupedPoint) -> tuple[translations_map_type, port_translations_map_type]:
    point_translates: translations_map_type = {}
    port_translates: port_translations_map_type = {}

    for lang, translation in point.translates.items():
        point_name, port_name = _extract_port_from_name(translation.name)
        if not port_name:
            continue

        point_translates[lang] = Translation(
            name=point_name,
            country=translation.country,
        )
        port_translates[lang] = PortTranslation(name=port_name)

    return point_translates, port_translates


def _convert_point_to_port(point: GroupedPoint) -> tuple[GroupedPort, translations_map_type]:
    """
    Converts a point to port
    :param point: a point descriptor
    :return: object with replaced translations
    """
    point_translates, port_translates = _extract_ports_from_all_translates(point)
    translates: port_translations_map_type = {}
    result = GroupedPort(
        ids=point.ids,
        external_ids=point.external_ids,
        translates=translates,
        companies=point.companies,
    )

    for lang, port_translate in port_translates.items():
        if not port_translate:
            continue

        translates[lang] = port_translate

    return result, point_translates


def _extend_grouped_point_with_port(base_point: GroupedPointWithPort, point: GroupedPoint) -> None:
    """Merge another same-name group into an already grouped point.

    Ids are sets, so they union without duplicates; companies are a list and
    must be added by ``company.id`` — the same company can serve both groups.
    """
    for internal_id in point.ids:
        base_point.ids.add(internal_id)
    for external_id in point.external_ids:
        base_point.external_ids.add(external_id)

    known_companies = {company.id for company in base_point.companies}
    for company in point.companies:
        if company.id not in known_companies:
            known_companies.add(company.id)
            base_point.companies.append(company)


def group_companies(
    points: list[RawPoint],
    external_companies: set | None = None,
    base_lang: str = "ru",
) -> list[GroupedPoint]:
    result: dict[str, GroupedPoint] = {}
    if not external_companies:
        external_companies = set()

    for point in points:
        key = point.translates[base_lang].name

        if key in result:
            # The same company can serve several points of one group (e.g.
            # two FESCO ids sharing an RU name); list it once. The dedup in
            # _extend_grouped_point_with_port/_absorb only covers companies
            # arriving from other groups, not duplicates born here.
            if point.company.id not in {company.id for company in result[key].companies}:
                result[key].companies.append(point.company)
            if point.company.id in external_companies:
                result[key].external_ids.add(str(point.id))
            else:
                result[key].ids.add(int(point.id))
        else:
            if point.company.id in external_companies:
                item = GroupedPoint(
                    external_ids={str(point.id)},
                    companies=[point.company],
                    translates=point.translates,
                )
            else:
                item = GroupedPoint(
                    ids={int(point.id)},
                    companies=[point.company],
                    translates=point.translates,
                )
            result[key] = item

    return list(result.values())


def group_transfers(
    grouped_by_company_points: list[GroupedPoint],
    excluded_company_ids: set[id_type] | None = None,
    base_lang: str = "ru",
) -> list[GroupedPointWithPort]:
    if not excluded_company_ids:
        excluded_company_ids = set()

    result: dict[str, GroupedPointWithPort] = {}

    for point in grouped_by_company_points:
        excluded = False
        for company in point.companies:
            if company.id in excluded_company_ids:
                excluded = True
                break

        if excluded:
            # Strip surrounding whitespace like the plain branch's plain name
            # (a port suffix still distinguishes excluded entries, as before),
            # so padded variants of one name land in a single entry.
            key = point.translates[base_lang].name.strip()
            if key in result:
                _extend_grouped_point_with_port(result[key], point)
            else:
                result[key] = GroupedPointWithPort(
                    ids=point.ids,
                    external_ids=point.external_ids,
                    companies=point.companies,
                    translates=point.translates,
                )
            continue

        point_name, port_name = _extract_port_from_name(point.translates[base_lang].name)
        if port_name:
            if point_name in result:
                result[point_name].ports.append(_convert_point_to_port(point)[0])
            else:
                port_descriptor, point_translates = _convert_point_to_port(point)
                result[point_name] = GroupedPointWithPort(
                    ports=[port_descriptor],
                    translates=point_translates,
                )

        elif point_name in result:
            _extend_grouped_point_with_port(result[point_name], point)
        else:
            result[point_name] = GroupedPointWithPort(
                ids=point.ids,
                external_ids=point.external_ids,
                companies=point.companies,
                translates=point.translates,
            )

    return list(result.values())


def raw_point_from_dict(data: Mapping[str, Any]) -> RawPoint:
    """Converts a raw input dictionary to a RawPoint object."""
    company = Company(id=data["company"]["id"], name=data["company"]["name"])
    translates = {}
    for lang, trans in data["translates"].items():
        translates[lang] = Translation(name=trans["name"], country=trans["country"])

    return RawPoint(id=data["id"], company=company, translates=translates)
