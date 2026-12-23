from unittest.mock import patch

from fastapi import APIRouter, FastAPI

import pytest
from data.cache.storage import LocalStorage
from data.settings.cached import get_setting_cached
from entrypoints.admin.api.cache_policies import router as cache_router
from entrypoints.admin.api.crud_factory import register_crud_routes
from entrypoints.admin.api.data_browser import router as db_router
from entrypoints.admin.dependencies.auth import request_auth
from entrypoints.admin.schemas.data_browser import CompanyResponse
from httpx import ASGITransport, AsyncClient
from services.cache.registry import CacheRegistry
from services.crud.companies import crud_companies
from services.crud.containers import crud_containers
from services.crud.points import crud_points
from services.crud.services import crud_services
from shared.database import Database, get_database
from shared.models.cache import CacheEntity
from shared.models.crud.companies import CompanyCreate
from shared.models.crud.containers import ContainerCreate
from shared.models.crud.points import PointCreate
from shared.models.crud.services import ServiceCreate
from shared.orm.cache_policy import CachePolicyModel
from shared.orm.company import CompanyModel


def _make_app(sqlite_db: Database) -> FastAPI:
    app = FastAPI()
    app.include_router(db_router)
    app.include_router(cache_router)
    app.dependency_overrides[request_auth] = lambda: None
    app.dependency_overrides[get_database] = lambda: sqlite_db
    return app


@pytest.mark.asyncio
async def test_company_http_round_trip(sqlite_db: Database):
    app = _make_app(sqlite_db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post("/db/companies", json={"name": "  Acme "})
        assert created.status_code == 201
        body = created.json()
        assert body["name"] == "Acme"
        company_id = body["id"]

        listed = await client.get("/db/companies", params={"q": "acm"})
        assert listed.status_code == 200
        assert [row["name"] for row in listed.json()] == ["Acme"]

        patched = await client.patch(f"/db/companies/{company_id}", json={"name": " Beta "})
        assert patched.status_code == 200
        assert patched.json()["name"] == "Beta"

        missing = await client.get("/db/companies/9999")
        assert missing.status_code == 404
        assert missing.json()["detail"] == "CompanyModel not found"

        deleted = await client.delete(f"/db/companies/{company_id}")
        assert deleted.status_code == 204
        gone = await client.get(f"/db/companies/{company_id}")
        assert gone.status_code == 404


@pytest.mark.asyncio
async def test_factory_validation_and_conflict_mapping(sqlite_db: Database):
    app = _make_app(sqlite_db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        bad_type = await client.get("/db/containers", params={"type": "XX"})
        assert bad_type.status_code == 422

        payload = {
            "lang": "EN",
            "origin": "Vladivostok",
            "synonyms": ["South"],
            "apply_mode": "SEARCH",
        }
        first = await client.post("/db/point-synonyms", json=payload)
        assert first.status_code == 201
        assert first.json()["synonyms"] == ["South"]

        duplicate = await client.post("/db/point-synonyms", json=payload)
        assert duplicate.status_code == 409
        assert duplicate.json()["detail"] == (
            "Point synonym with this lang, origin and apply mode already exists"
        )

        invalid_setting = await client.post(
            "/db/settings",
            json={"group": "g", "name": "n", "value_type": "INT", "value": "abc"},
        )
        assert invalid_setting.status_code == 400

        stats = await client.get("/db/route-segments/stats")
        assert stats.status_code == 200
        assert stats.json()["total_segments"] == 0


async def _enabled_settings_registry(sqlite_db: Database, sqlite_session) -> CacheRegistry:
    sqlite_session.add(
        CachePolicyModel(
            source=None, entity=CacheEntity.SETTINGS.value, enabled=True, ttl=60
        )
    )
    await sqlite_session.commit()
    registry = CacheRegistry(storage=LocalStorage())
    with patch("services.cache.registry.get_database", return_value=sqlite_db):
        await registry.load()
    return registry


@pytest.mark.asyncio
async def test_settings_http_round_trip_syncs_cache(sqlite_db: Database, sqlite_session, monkeypatch):
    registry = await _enabled_settings_registry(sqlite_db, sqlite_session)
    monkeypatch.setattr("data.settings.cached.get_cache_registry", lambda: registry)
    monkeypatch.setattr("services.crud.cached.get_cache_registry", lambda: registry)

    app = _make_app(sqlite_db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post(
            "/db/settings",
            json={"group": "g1", "name": "n1", "value_type": "INT", "value": "42"},
        )
        assert created.status_code == 201, created.text
        setting_id = created.json()["id"]

        item = await get_setting_cached("g1", "n1", session=sqlite_session)
        assert item is not None
        assert item.value == 42

        renamed = await client.patch(f"/db/settings/{setting_id}", json={"group": "g2"})
        assert renamed.status_code == 200, renamed.text
        assert await get_setting_cached("g1", "n1", session=sqlite_session) is None
        item = await get_setting_cached("g2", "n1", session=sqlite_session)
        assert item is not None
        assert item.value == 42

        deleted = await client.delete(f"/db/settings/{setting_id}")
        assert deleted.status_code == 204
        assert await get_setting_cached("g2", "n1", session=sqlite_session) is None


@pytest.mark.asyncio
async def test_cache_policy_patch_reloads_registry_and_missing_is_404(
    sqlite_db: Database, monkeypatch
):
    async with sqlite_db.session_context() as session:
        session.add(
            CachePolicyModel(source="fesco", entity=CacheEntity.ROUTES.value, enabled=True, ttl=10)
        )
    registry = CacheRegistry(storage=LocalStorage())
    monkeypatch.setattr("services.cache.registry.get_database", lambda: sqlite_db)
    await registry.load()
    monkeypatch.setattr(
        "entrypoints.admin.api.cache_policies.get_cache_registry", lambda: registry
    )

    app = _make_app(sqlite_db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        missing_entries = await client.get("/cache/policies/9999/entries")
        assert missing_entries.status_code == 404
        missing_invalidate = await client.post("/cache/policies/9999/invalidate")
        assert missing_invalidate.status_code == 404

        policies = await client.get("/cache/policies")
        assert policies.status_code == 200
        policy_id = policies.json()[0]["id"]

        patched = await client.patch(f"/cache/policies/{policy_id}", json={"ttl": 99})
        assert patched.status_code == 200, patched.text
        assert patched.json()["ttl"] == 99
        assert registry.backend(CacheEntity.ROUTES, source="fesco").ttl() == 99


@pytest.mark.asyncio
async def test_type_filters_http(sqlite_db: Database):
    app = _make_app(sqlite_db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Route segments accepted lowercase on master and still do.
        route_type = await client.get("/db/route-segments", params={"type": "sea"})
        assert route_type.status_code == 200
        assert route_type.json() == []

        invalid_route_type = await client.get("/db/route-segments", params={"type": "XX"})
        assert invalid_route_type.status_code == 400

        container_upper = await client.get("/db/containers", params={"type": "DC"})
        assert container_upper.status_code == 200
        container_lower = await client.get("/db/containers", params={"type": "dc"})
        assert container_lower.status_code == 422


@pytest.mark.asyncio
async def test_route_segment_http_update_replaces_prices(sqlite_db: Database, sqlite_session):
    company = await crud_companies.create(sqlite_session, CompanyCreate(name="Carrier"))
    start = await crud_points.create(sqlite_session, PointCreate(city="Alpha", country="AA"))
    end = await crud_points.create(sqlite_session, PointCreate(city="Beta", country="BB"))
    container = await crud_containers.create(
        sqlite_session,
        ContainerCreate(size=20, weight_from=1, weight_to=2, name="Dry", type="DC"),
    )
    service = await crud_services.create(
        sqlite_session,
        ServiceCreate(name="Lift", internal_name="lift", description="d"),
    )

    def payload(value: float, currency: str, service_price: float) -> dict:
        return {
            "company_id": company.id,
            "start_point_id": start.id,
            "end_point_id": end.id,
            "effective_from": "2026-01-01",
            "effective_to": "2026-12-31",
            "type": "SEA",
            "container_transfer_terms": "FIFO",
            "container_shipment_terms": "FOB",
            "container_owner": "COC",
            "prices": [{"container_id": container.id, "value": value, "currency": currency}],
            "services": [{"service_id": service.id, "currency": "eur", "price": service_price}],
        }

    app = _make_app(sqlite_db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post("/db/route-segments", json=payload(10, "usd", 3))
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["effective_from"] == "2026-01-01"
        assert body["prices"][0]["value"] == 10
        assert body["prices"][0]["currency"] == "USD"
        assert body["services"][0]["price"] == 3
        segment_id = body["id"]

        updated = await client.put(f"/db/route-segments/{segment_id}", json=payload(20, "eur", 5))
        assert updated.status_code == 200, updated.text
        assert len(updated.json()["prices"]) == 1
        assert updated.json()["prices"][0]["value"] == 20
        assert updated.json()["prices"][0]["currency"] == "EUR"
        assert len(updated.json()["services"]) == 1
        assert updated.json()["services"][0]["price"] == 5


def test_openapi_exposes_factory_routes(sqlite_db: Database):
    spec = _make_app(sqlite_db).openapi()
    assert "/db/companies" in spec["paths"]
    company_params = {
        param["name"] for param in spec["paths"]["/db/companies"]["get"]["parameters"]
    }
    assert "q" in company_params
    assert "/db/route-segments/{entity_id}" in spec["paths"]
    assert "patch" in spec["paths"]["/cache/policies/{entity_id}"]


@pytest.mark.asyncio
async def test_on_write_hook_failure_does_not_break_committed_response(sqlite_db: Database):
    async def failing_hook(event, background_tasks) -> None:
        raise RuntimeError("hook boom")

    router = APIRouter()
    register_crud_routes(
        router,
        name="hookfail_companies",
        path="/hookfail-companies",
        service=crud_companies,
        response_schema=CompanyResponse,
        operations={"create", "get"},
        on_write=failing_hook,
    )
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[request_auth] = lambda: None
    app.dependency_overrides[get_database] = lambda: sqlite_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post("/hookfail-companies", json={"name": "Committed"})
        assert created.status_code == 201, created.text
        fetched = await client.get(f"/hookfail-companies/{created.json()['id']}")
        assert fetched.status_code == 200
        assert fetched.json()["name"] == "Committed"


async def _crud_registry(sqlite_db: Database, sqlite_session, *, enabled: bool = True):
    sqlite_session.add(
        CachePolicyModel(source=None, entity=CacheEntity.CRUD.value, enabled=enabled, ttl=60)
    )
    await sqlite_session.commit()
    registry = CacheRegistry(storage=LocalStorage())
    with patch("services.cache.registry.get_database", return_value=sqlite_db):
        await registry.load()
    return registry


@pytest.mark.asyncio
async def test_response_cache_until_write(sqlite_db: Database, sqlite_session, monkeypatch):
    registry = await _crud_registry(sqlite_db, sqlite_session)
    monkeypatch.setattr(
        "entrypoints.admin.api.crud_factory.get_cache_registry", lambda: registry
    )
    backend = registry.backend(CacheEntity.CRUD)

    app = _make_app(sqlite_db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post("/db/companies", json={"name": "Acme"})
        assert created.status_code == 201, created.text
        company_id = created.json()["id"]
        # Create primes the get key.
        assert await backend.get("companies", str(company_id)) is not None
        listed = await client.get("/db/companies")
        assert [item["name"] for item in listed.json()] == ["Acme"]

        # Direct DB changes are invisible while cached.
        async with sqlite_db.session_context() as session:
            row = await session.get(CompanyModel, company_id)
            row.name = "Direct"
        fetched = await client.get(f"/db/companies/{company_id}")
        assert fetched.json()["name"] == "Acme"
        listed = await client.get("/db/companies")
        assert [item["name"] for item in listed.json()] == ["Acme"]

        async with sqlite_db.session_context() as session:
            session.add(CompanyModel(name="Direct2"))
        listed = await client.get("/db/companies")
        assert [item["name"] for item in listed.json()] == ["Acme"]

        # A write through the API flushes and primes fresh values.
        patched = await client.patch(f"/db/companies/{company_id}", json={"name": "Beta"})
        assert patched.status_code == 200, patched.text
        fetched = await client.get(f"/db/companies/{company_id}")
        assert fetched.json()["name"] == "Beta"
        listed = await client.get("/db/companies")
        assert [item["name"] for item in listed.json()] == ["Beta", "Direct2"]


@pytest.mark.asyncio
async def test_response_cache_disabled_policy_passes_through(
    sqlite_db: Database, sqlite_session, monkeypatch
):
    registry = await _crud_registry(sqlite_db, sqlite_session, enabled=False)
    monkeypatch.setattr(
        "entrypoints.admin.api.crud_factory.get_cache_registry", lambda: registry
    )

    app = _make_app(sqlite_db)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post("/db/companies", json={"name": "Acme"})
        company_id = created.json()["id"]
        async with sqlite_db.session_context() as session:
            row = await session.get(CompanyModel, company_id)
            row.name = "Direct"
        fetched = await client.get(f"/db/companies/{company_id}")
        assert fetched.json()["name"] == "Direct"
