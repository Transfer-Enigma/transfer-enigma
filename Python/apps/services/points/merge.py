from services.point_synonyms.apply import load_merge_synonyms
from shared.database import get_database
from shared.models.group_points import GroupedPointWithPort, PortTranslation, Translation
from shared.models.lang import Lang

from .group import _extract_port_from_name

MergeRule = tuple[Lang, str, list[str]]


def _match_key(value: str) -> str:
    name, _port = _extract_port_from_name(value)
    return name.casefold()


def _prepare_rule(rule: MergeRule) -> MergeRule | None:
    lang, origin, synonyms = rule
    origin_name, _origin_port = _extract_port_from_name(origin)
    if not origin_name:
        return None
    cleaned: list[str] = []
    seen: set[str] = set()
    for synonym in synonyms:
        name, _port = _extract_port_from_name(synonym)
        key = name.casefold()
        if not name or key == origin_name.casefold() or key in seen:
            continue
        seen.add(key)
        cleaned.append(name)
    return lang, origin_name, cleaned


def _rule_point_indices(points: list[GroupedPointWithPort], rules: list[MergeRule]) -> list[set[int]]:
    point_keys = [
        (index, lang_key, _match_key(translate.name))
        for index, point in enumerate(points)
        for lang_key, translate in point.translates.items()
    ]
    matches: list[set[int]] = []
    for lang, origin, synonyms in rules:
        lang_key = lang.lower()
        names = {_match_key(origin)}
        names.update(_match_key(synonym) for synonym in synonyms)
        matches.append(
            {index for index, point_lang, key in point_keys if point_lang == lang_key and key in names}
        )
    return matches


def _build_components(matches: list[set[int]]) -> list[set[int]]:
    parent: dict[int, int] = {}

    def find(node: int) -> int:
        parent.setdefault(node, node)
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node

    for matched in matches:
        if not matched:
            continue
        # Register lone matches too: a single matched point still forms its own component.
        first = min(matched)
        root = find(first)
        for other in matched:
            if other == first:
                continue
            other_root = find(other)
            if other_root != root:
                parent[other_root] = root

    groups: dict[int, set[int]] = {}
    for node in parent:
        groups.setdefault(find(node), set()).add(node)
    return list(groups.values())


def _canonical_index(points: list[GroupedPointWithPort], members: list[int], rules: list[MergeRule]) -> int:
    for index in members:
        for lang, origin, _synonyms in rules:
            translate = points[index].translates.get(lang.lower())
            if translate is not None and _match_key(translate.name) == _match_key(origin):
                return index
    return members[0]


def _canonical_name(origin: str, current: str) -> str:
    _name, origin_port = _extract_port_from_name(origin)
    if origin_port:
        return origin
    _current_name, current_port = _extract_port_from_name(current)
    return f"{origin} ({current_port})" if current_port else origin


def _absorb(base: GroupedPointWithPort, other: GroupedPointWithPort) -> None:
    base.ids.update(other.ids)
    base.external_ids.update(other.external_ids)
    base.companies.update(other.companies)

    known_ports = {(frozenset(port.ids), frozenset(port.external_ids)): port for port in base.ports}
    for port in other.ports:
        key = (frozenset(port.ids), frozenset(port.external_ids))
        kept = known_ports.get(key)
        if kept is None:
            known_ports[key] = port
            base.ports.append(port)
            continue
        kept.companies.update(port.companies)
        for lang, translate in port.translates.items():
            kept.translates.setdefault(
                lang, PortTranslation(name=translate.name) if translate is not None else None
            )

    # Copy the translation so the rename below cannot mutate the variant object.
    for point_lang, point_translate in other.translates.items():
        base.translates.setdefault(
            point_lang, Translation(name=point_translate.name, country=point_translate.country)
        )


def _borrow_translate(
    points: list[GroupedPointWithPort], members: list[int], lang_key: str
) -> Translation | None:
    for index in members:
        translate = points[index].translates.get(lang_key)
        if translate is not None:
            return translate
    return None


def _add_synonym(
    synonyms: dict[str, list[str]], seen_names: dict[str, set[str]], map_key: str, name: str
) -> None:
    key = name.casefold()
    if not name or key in seen_names[map_key]:
        return
    seen_names[map_key].add(key)
    synonyms.setdefault(map_key, []).append(name)


def _finalize(
    points: list[GroupedPointWithPort],
    canonical: int,
    members: list[int],
    rules: list[MergeRule],
) -> None:
    point = points[canonical]
    origin: dict[str, str] = {}
    synonyms: dict[str, list[str]] = {}
    seen_names: dict[str, set[str]] = {}

    for lang, rule_origin, rule_synonyms in rules:
        lang_key = lang.lower()
        map_key = lang.upper()
        seen_names.setdefault(map_key, set())
        plain_origin, _port = _extract_port_from_name(rule_origin)
        if map_key not in origin:
            origin[map_key] = plain_origin
            seen_names[map_key].add(plain_origin.casefold())
            translate = point.translates.get(lang_key)
            if translate is None:
                borrowed = _borrow_translate(points, members, lang_key)
                if borrowed is not None:
                    translate = Translation(name=borrowed.name, country=borrowed.country)
                    point.translates[lang_key] = translate
            if translate is not None:
                translate.name = _canonical_name(rule_origin, translate.name)
        else:
            _add_synonym(synonyms, seen_names, map_key, plain_origin)
        for synonym in rule_synonyms:
            _add_synonym(synonyms, seen_names, map_key, synonym)

    point.origin = origin
    point.synonyms = synonyms


def merge_synonym_points(
    points: list[GroupedPointWithPort], rules: list[MergeRule]
) -> list[GroupedPointWithPort]:
    """Fold matched points transitively across languages and attach fold maps.

    Rules are sorted by (lang, origin) here so row order cannot decide the outcome.
    """
    if not points or not rules:
        return list(points)

    prepared = [cleaned for rule in rules if (cleaned := _prepare_rule(rule)) is not None]
    prepared.sort(key=lambda rule: (rule[0], rule[1]))
    if not prepared:
        return list(points)

    matches = _rule_point_indices(points, prepared)
    if not any(matches):
        return list(points)

    component_by_canonical: dict[int, tuple[list[int], list[MergeRule]]] = {}
    canonical_of: dict[int, int] = {}
    for component in _build_components(matches):
        members = sorted(component)
        component_rules = [
            rule for index, rule in enumerate(prepared) if matches[index] & component
        ]
        component_head = _canonical_index(points, members, component_rules)
        component_by_canonical[component_head] = (members, component_rules)
        for index in members:
            canonical_of[index] = component_head

    result: list[GroupedPointWithPort] = []
    for index, point in enumerate(points):
        canonical = canonical_of.get(index)
        if canonical is None:
            result.append(point)
        elif index == canonical:
            members, component_rules = component_by_canonical[canonical]
            _finalize(points, canonical, members, component_rules)
            result.append(point)
        else:
            # Union is visible either way: both names point at the same object.
            _absorb(points[canonical], point)
    return result


async def merge_points_by_synonyms(points: list[GroupedPointWithPort]) -> list[GroupedPointWithPort]:
    """The rules session is opened and closed right away: holding one for
    the whole request would pin a pool connection while gathering runs.
    """
    async with get_database().session_context() as session:
        rules = await load_merge_synonyms(session)
    return merge_synonym_points(points, rules)
