from entrypoints.admin.api.cache_policies import router as cache_router
from entrypoints.admin.api.data_browser import router as db_router


def _route_table(router):
    return [
        (route.path, frozenset(route.methods or []))
        for route in router.routes
        if getattr(route, "methods", None)
    ]


def test_data_browser_registers_all_resources():
    routes = _route_table(db_router)
    for path in (
        "/db/companies",
        "/db/points",
        "/db/point-synonyms",
        "/db/containers",
        "/db/route-segments",
        "/db/services",
        "/db/drop-off",
        "/db/settings",
    ):
        assert (path, frozenset({"GET"})) in routes
        assert (path, frozenset({"POST"})) in routes
    item_routes = [path for path, _ in routes if "{entity_id}" in path]
    assert item_routes


def test_route_segments_stats_is_registered_before_entity_id():
    paths = [path for path, _ in _route_table(db_router)]
    assert paths.index("/db/route-segments/stats") < paths.index("/db/route-segments/{entity_id}")


def test_cache_policies_exposes_only_list_get_patch_from_factory():
    routes = _route_table(cache_router)
    assert ("/cache/policies", frozenset({"GET"})) in routes
    assert ("/cache/policies/{entity_id}", frozenset({"GET"})) in routes
    assert ("/cache/policies/{entity_id}", frozenset({"PATCH"})) in routes
    assert ("/cache/policies", frozenset({"POST"})) not in routes
    assert ("/cache/policies/{entity_id}", frozenset({"PUT"})) not in routes
    assert ("/cache/policies/{entity_id}", frozenset({"DELETE"})) not in routes
    assert ("/cache/policies/invalidate", frozenset({"POST"})) in routes
