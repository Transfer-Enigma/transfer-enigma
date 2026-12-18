from __future__ import annotations

import contextlib
import os
import uuid
from collections.abc import Iterator

import httpx
import pytest

DEFAULT_BASE_URL = "http://127.0.0.1:8090"
DEFAULT_ADMIN_LOGIN = "admin"
DEFAULT_ADMIN_PASSWORD = "admin"
REQUEST_TIMEOUT_SECONDS = 60.0


def login_admin(client: httpx.Client, login: str, password: str) -> None:
    response = client.post("/api/user/login", json={"login": login, "password": password})
    assert response.status_code == 200, f"Admin login failed: {response.status_code} {response.text}"


def _post_created(client: httpx.Client, path: str, payload: dict) -> dict:
    response = client.post(path, json=payload)
    assert response.status_code == 201, f"POST {path} failed: {response.status_code} {response.text}"
    return response.json()


@pytest.fixture(scope="session")
def base_url() -> str:
    return os.getenv("LIVE_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


@pytest.fixture(scope="session")
def admin_credentials() -> tuple[str, str]:
    return (
        os.getenv("ADMIN_LOGIN", DEFAULT_ADMIN_LOGIN),
        os.getenv("ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD),
    )


@pytest.fixture(scope="session")
def run_id() -> str:
    return uuid.uuid4().hex[:10]


@pytest.fixture()
def anonymous_client(base_url: str) -> Iterator[httpx.Client]:
    with httpx.Client(base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS) as client:
        yield client


@pytest.fixture(scope="session")
def admin_client(base_url: str, admin_credentials: tuple[str, str]) -> Iterator[httpx.Client]:
    with httpx.Client(base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS) as client:
        login_admin(client, *admin_credentials)
        yield client


@pytest.fixture(scope="session")
def seeded_data(admin_client: httpx.Client, run_id: str) -> Iterator[dict]:
    company = _post_created(
        admin_client,
        "/admin/api/db/companies",
        {"name": f"Live Company {run_id}"},
    )
    start_point = _post_created(
        admin_client,
        "/admin/api/db/points",
        {
            "city": f"LiveStart {run_id}",
            "country": "LiveStartCountry",
            "RU_city": f"LiveStartRu {run_id}",
            "RU_country": "LiveStartRuCountry",
        },
    )
    end_point = _post_created(
        admin_client,
        "/admin/api/db/points",
        {
            "city": f"LiveEnd {run_id}",
            "country": "LiveEndCountry",
            "RU_city": f"LiveEndRu {run_id}",
            "RU_country": "LiveEndRuCountry",
        },
    )
    container = _post_created(
        admin_client,
        "/admin/api/db/containers",
        {
            "size": 20,
            "weight_from": 1,
            "weight_to": 30,
            "name": f"Live 20DC {run_id}",
            "type": "DC",
        },
    )
    service = _post_created(
        admin_client,
        "/admin/api/db/services",
        {
            "name": f"Live Service {run_id}",
            "internal_name": f"live_service_{run_id}",
            "description": "Live test service",
            "hint": None,
            "mandatory": False,
            "default": True,
        },
    )
    route_segment = _post_created(
        admin_client,
        "/admin/api/db/route-segments",
        {
            "company_id": company["id"],
            "start_point_id": start_point["id"],
            "end_point_id": end_point["id"],
            "dropp_off_point_id": None,
            "effective_from": "2030-01-01",
            "effective_to": "2030-12-31",
            "comment": f"Live route {run_id}",
            "timetable": "daily",
            "is_through": True,
            "type": "SEA",
            "container_transfer_terms": "FIFO",
            "container_shipment_terms": "FOR",
            "container_owner": "COC",
            "prices": [
                {
                    "container_id": container["id"],
                    "value": 1000.0,
                    "currency": "USD",
                    "conversation_percents": 0,
                }
            ],
            "services": [
                {
                    "service_id": service["id"],
                    "container_id": container["id"],
                    "currency": "USD",
                    "price": 100.0,
                }
            ],
        },
    )
    drop_off = _post_created(
        admin_client,
        "/admin/api/db/drop-off",
        {
            "container_id": container["id"],
            "company_id": company["id"],
            "start_point_id": start_point["id"],
            "end_point_id": end_point["id"],
            "effective_from": "2030-01-01",
            "effective_to": "2030-12-31",
            "price": 50.0,
            "conversation_percents": 0,
            "currency": "USD",
        },
    )
    demo_guest = _post_created(
        admin_client,
        "/admin/api/demo-guests",
        {
            "uid": f"live-guest-{run_id}",
            "sea_profit": 0,
            "sea_profit_currency": "USD",
            "rail_profit": 0,
            "rail_profit_currency": "USD",
        },
    )
    synonym = _post_created(
        admin_client,
        "/admin/api/db/point-synonyms",
        {
            "lang": "EN",
            "origin": f"LiveOrigin{run_id}",
            "synonyms": [f"LiveSynonym{run_id}"],
            "apply_mode": "SEARCH",
        },
    )

    data = {
        "company": company,
        "start_point": start_point,
        "end_point": end_point,
        "container": container,
        "service": service,
        "route_segment": route_segment,
        "drop_off": drop_off,
        "demo_guest": demo_guest,
        "synonym": synonym,
    }

    try:
        yield data
    finally:
        cleanup_paths = [
            f"/admin/api/demo-guests/{demo_guest['id']}",
            f"/admin/api/db/point-synonyms/{synonym['id']}",
            f"/admin/api/db/drop-off/{drop_off['id']}",
            f"/admin/api/db/route-segments/{route_segment['id']}",
            f"/admin/api/db/services/{service['id']}",
            f"/admin/api/db/containers/{container['id']}",
            f"/admin/api/db/points/{end_point['id']}",
            f"/admin/api/db/points/{start_point['id']}",
            f"/admin/api/db/companies/{company['id']}",
        ]
        for path in cleanup_paths:
            with contextlib.suppress(Exception):
                admin_client.delete(path)
