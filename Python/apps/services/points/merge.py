"""Fold points that SEARCH_MERGE rules declare to be the same point."""

from shared.models.group_points import GroupedPointWithPort, PortTranslation, Translation

from .group import _extract_port_from_name

# (lang, origin, synonyms) — as loaded by load_merge_synonyms.
MergeRule = tuple[str, str, list[str]]


def _match_key(value: str) -> str:
    """Casefolded name without its trailing ``(port)`` suffix."""
    name, _port = _extract_port_from_name(value)
    return name.casefold()


def _prepare_rule(rule: MergeRule) -> MergeRule | None:
    """Drop unusable synonyms and strip the port suffix off the origin and synonyms kept.

    The suffix never takes part in matching (a rule name is a plain point
    name), and the merged point must expose its names the same way.
    """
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
    """Every point index each rule matches — no ownership: one point may serve several rules."""
    # Match keys are computed once per point/translation instead of once per
    # rule: the port-extraction regex dominates when both lists are long.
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
    """Transitively group the points that share a rule (equivalence closure).

    Two rules joined by a common point pull both of their matches into one
    component, so a chain crossing languages (``A~C`` by a RU rule, ``B~C`` by
    an EN rule) still folds into a single result.
    """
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
        # find() registers the first node even when it is the only member —
        # a lone rule match must still form a component of its own. Which
        # node becomes the root does not affect the component sets.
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
    # Components are disjoint, so their processing order is irrelevant; the
    # caller emits each component at its canonical point's position.
    return list(groups.values())


def _canonical_index(points: list[GroupedPointWithPort], members: list[int], rules: list[MergeRule]) -> int:
    """The member named after some rule's origin, else the first member."""
    for index in members:
        for lang, origin, _synonyms in rules:
            translate = points[index].translates.get(lang.lower())
            if translate is not None and _match_key(translate.name) == _match_key(origin):
                return index
    return members[0]


def _canonical_name(origin: str, current: str) -> str:
    """The displayed name after folding: the rule's origin, keeping a port suffix."""
    _name, origin_port = _extract_port_from_name(origin)
    if origin_port:
        return origin
    _current_name, current_port = _extract_port_from_name(current)
    return f"{origin} ({current_port})" if current_port else origin


def _absorb(base: GroupedPointWithPort, other: GroupedPointWithPort) -> None:
    """Union a folded variant into its canonical point, without duplicates."""
    base.ids.update(other.ids)
    base.external_ids.update(other.external_ids)

    known_companies = {company.id for company in base.companies}
    for company in other.companies:
        if company.id not in known_companies:
            known_companies.add(company.id)
            base.companies.append(company)

    known_ports = {(frozenset(port.ids), frozenset(port.external_ids)): port for port in base.ports}
    for port in other.ports:
        key = (frozenset(port.ids), frozenset(port.external_ids))
        kept = known_ports.get(key)
        if kept is None:
            known_ports[key] = port
            base.ports.append(port)
            continue
        # The same port reached via another variant: union its companies
        # (and any missing translations) into the kept port instead of
        # dropping them with the duplicate.
        known = {company.id for company in kept.companies}
        for company in port.companies:
            if company.id not in known:
                known.add(company.id)
                kept.companies.append(company)
        for lang, translate in port.translates.items():
            kept.translates.setdefault(
                lang, PortTranslation(name=translate.name) if translate is not None else None
            )

    # A port-extracted point can lose a language on the way; keep whatever
    # the variant still has so the merged point stays visible in it. Copy the
    # translation so the canonical rename in _finalize cannot mutate the
    # absorbed variant's object.
    for point_lang, point_translate in other.translates.items():
        base.translates.setdefault(
            point_lang, Translation(name=point_translate.name, country=point_translate.country)
        )


def _borrow_translate(
    points: list[GroupedPointWithPort], members: list[int], lang_key: str
) -> Translation | None:
    """A member's translation for a language the canonical point is missing."""
    for index in members:
        translate = points[index].translates.get(lang_key)
        if translate is not None:
            return translate
    return None


def _add_synonym(
    synonyms: dict[str, list[str]], seen_names: dict[str, set[str]], map_key: str, name: str
) -> None:
    """Append a name once per language, keeping the insertion order."""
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
    """Rewrite the canonical point to the rules' origins and attach their names.

    The rules arrive sorted by ``(lang, origin)``; per language the first rule
    owns the rename and the origin, later rules of the same language only
    contribute their origin and synonyms as extra searchable names.
    """
    point = points[canonical]
    origin: dict[str, str] = {}
    synonyms: dict[str, list[str]] = {}
    seen_names: dict[str, set[str]] = {}

    for lang, rule_origin, rule_synonyms in rules:
        # Translates dicts are keyed lowercase; the fold maps exposed in the
        # API use the enum convention ("RU"/"EN"), the same casing the SEARCH
        # synonyms endpoint returns — one convention in every payload.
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
                    # Copy before the rename below, so the variant whose
                    # translation this is keeps its own name.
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
    """Fold every point a SEARCH_MERGE rule matches into a single result.

    Points whose name in the rule's language (the trailing ``(port)`` suffix
    never counts) equals the rule's origin or one of its synonyms become one
    point: ids, companies and ports are unioned — internal and external
    (FESCO) points fold together alike — and the result carries the fold maps
    ``origin``/``synonyms`` keyed by rule language. Matching is closed under
    transitivity, so points connected through rules of different languages
    fold too; each component is renamed to its first rule per language. The
    rules are re-sorted by ``(lang, origin)`` here, so the outcome does not
    depend on the caller or the database. Points no rule touches pass through
    unchanged with two empty maps. Each component's canonical point is mutated
    in place (renamed, absorbs the variants); absorbed points are left
    unchanged.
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
            # The canonical point may appear later in the list; the union is
            # visible either way because both point at the same object.
            _absorb(points[canonical], point)
    return result
