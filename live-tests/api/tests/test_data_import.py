import contextlib
import os
from pathlib import Path

import httpx
import pytest

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
FIXTURE_ORIGINS = {
    "Xlsx Newport",
    "Икс Новыйпорт",
    "Xlsx Fold One",
    "Xlsx Alpha",
    "Икс Бета",
    "Xlsx Gamma",
    "Xlsx Beta",
    "Xlsx Delta",
}


def _upload(
    admin_client: httpx.Client, name: str, containers_ws_name: str | None = None
) -> httpx.Response:
    payload = (DATA_DIR / name).read_bytes()
    params = {
        "sea_routes_ws_name": "SEA",
        "rail_routes_ws_name": "RAIL",
        "truck_routes_ws_name": "TRUCK",
        "dropp_routes_ws_name": "DROPP",
        "points_ws_name": "POINTS",
        "services_ws_name": "SERVICES",
        "synonyms_ws_name": "SYNONYMS",
    }
    if containers_ws_name is not None:
        params["containers_ws_name"] = containers_ws_name
    return admin_client.post(
        "/admin/api/data/update-from-gsheets",
        params=params,
        files={"data_file": (name, payload, XLSX_MIME)},
    )


def _custom_container(admin_client: httpx.Client) -> dict | None:
    response = admin_client.get(
        "/admin/api/db/containers", params={"size": 20, "type": "HC"}
    )
    assert response.status_code == 200
    for container in response.json():
        if container["weight_from"] == 28 and container["weight_to"] == 32:
            return container
    return None


def _delete_custom_container(admin_client: httpx.Client) -> None:
    container = _custom_container(admin_client)
    if container is not None:
        with contextlib.suppress(Exception):
            admin_client.delete(f"/admin/api/db/containers/{container['id']}")


def _catalog_entry(admin_client: httpx.Client, designation: str) -> dict | None:
    response = admin_client.get("/api/v3/containers")
    assert response.status_code == 200, response.text
    for entry in response.json():
        if entry["designation"] == designation:
            return entry
    return None


def _company_id(admin_client: httpx.Client, company_name: str) -> int | None:
    response = admin_client.get("/admin/api/db/companies", params={"q": company_name})
    assert response.status_code == 200
    for company in response.json():
        if company["name"] == company_name:
            return company["id"]
    return None


def _company_routes(admin_client: httpx.Client, company_name: str) -> list[dict]:
    company_id = _company_id(admin_client, company_name)
    if company_id is None:
        return []
    response = admin_client.get("/admin/api/db/route-segments", params={"company_id": company_id})
    assert response.status_code == 200
    return response.json()


def _company_dropp(admin_client: httpx.Client, company_name: str) -> list[dict]:
    company_id = _company_id(admin_client, company_name)
    if company_id is None:
        return []
    response = admin_client.get("/admin/api/db/drop-off", params={"company_id": company_id})
    assert response.status_code == 200
    return response.json()


def _xlsx_points(admin_client: httpx.Client) -> list[dict]:
    response = admin_client.get("/admin/api/db/points", params={"city": "Xlsx"})
    assert response.status_code == 200
    return [point for point in response.json() if point["city"].startswith("Xlsx")]


def _point_id(admin_client: httpx.Client, city: str) -> int:
    for point in _xlsx_points(admin_client):
        if point["city"] == city:
            return point["id"]
    raise AssertionError(f"Point {city!r} not found")


def _cleanup(admin_client: httpx.Client, companies: list[str]) -> None:
    for company_name in companies:
        for route in _company_routes(admin_client, company_name):
            with contextlib.suppress(Exception):
                admin_client.delete(f"/admin/api/db/route-segments/{route['id']}")
        for dropp in _company_dropp(admin_client, company_name):
            with contextlib.suppress(Exception):
                admin_client.delete(f"/admin/api/db/drop-off/{dropp['id']}")
    for point in _xlsx_points(admin_client):
        with contextlib.suppress(Exception):
            admin_client.delete(f"/admin/api/db/points/{point['id']}")
    synonyms = admin_client.get("/admin/api/db/point-synonyms")
    if synonyms.status_code == 200:
        for synonym in synonyms.json():
            if synonym["origin"] in FIXTURE_ORIGINS:
                with contextlib.suppress(Exception):
                    admin_client.delete(f"/admin/api/db/point-synonyms/{synonym['id']}")


def _warning_text(body: dict) -> str:
    return "\n".join(str(warning) for warning in body.get("warnings", []))


def test_import_basic_fixture(admin_client: httpx.Client) -> None:
    companies = ["XLSXSEA", "XLSXRAIL", "XLSXTRUCK"]
    _cleanup(admin_client, companies)
    try:
        response = _upload(admin_client, "01-basic.xlsx")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["routesCount"] == "13"
        assert body["routesInsertedCount"] == "12"
        assert body["routesUpdatedCount"] == "1"
        assert body["warnings"] == []

        assert len(_company_routes(admin_client, "XLSXSEA")) == 6
        assert len(_company_routes(admin_client, "XLSXRAIL")) == 4
        assert len(_company_routes(admin_client, "XLSXTRUCK")) == 2

        cities = {point["city"] for point in _xlsx_points(admin_client)}
        assert cities == {
            "Xlsx Alpha", "Xlsx Beta", "Xlsx Gamma", "Xlsx Delta",
            "Xlsx Newport", "Xlsx Fold One", "Xlsx Fold Two",
            "Xlsx Gamma (TERMSEA)", "Xlsx Alpha (TERMRAIL)", "Xlsx Alpha (TERMDROP)",
        }

        synonyms = admin_client.get("/admin/api/db/point-synonyms").json()
        beta_search = [
            item for item in synonyms
            if item["origin"] == "Xlsx Beta" and item["apply_mode"] == "SEARCH"
        ]
        assert beta_search and beta_search[0]["synonyms"] == ["Xlsx Beta Town", "Xlsx Beta Port"]
        assert any(
            item["origin"] == "Xlsx Fold One" and item["apply_mode"] == "SEARCH_MERGE"
            for item in synonyms
        )

        reimport = _upload(admin_client, "01-basic.xlsx")
        assert reimport.status_code == 200, reimport.text
        assert len(_company_routes(admin_client, "XLSXSEA")) == 6

        calculate = admin_client.post(
            "/api/v2/routes/calculate",
            json={
                "dispatchDate": "2030-06-15",
                "departureInternalIds": [_point_id(admin_client, "Xlsx Alpha")],
                "destinationInternalIds": [_point_id(admin_client, "Xlsx Beta")],
                "departureExternalIds": [],
                "destinationExternalIds": [],
                "cargoWeight": 10,
                "containerType": "20DC",
                "headTruck": False,
                "tailTruck": False,
            },
        )
        assert calculate.status_code == 200, calculate.text
        routes = calculate.json()["routes"]
        assert any(
            route[0] and route[0][0]["company"] == "XLSXSEA"
            and route[0][0]["prices"][0]["value"] == 1000.0
            for route in routes
        )
    finally:
        _cleanup(admin_client, companies)


def test_import_containers_sheet_is_optional(admin_client: httpx.Client) -> None:
    companies = ["XLSXSEA", "XLSXRAIL", "XLSXTRUCK"]
    _cleanup(admin_client, companies)
    _delete_custom_container(admin_client)
    try:
        without_sheet = _upload(admin_client, "01-basic.xlsx")
        assert without_sheet.status_code == 200, without_sheet.text
        assert _custom_container(admin_client) is None

        with_sheet = _upload(admin_client, "01-basic.xlsx", containers_ws_name="CONTAINERS")
        assert with_sheet.status_code == 200, with_sheet.text

        custom = _custom_container(admin_client)
        assert custom is not None
        assert custom["name"] == "Xlsx Custom 20HC"

        catalog_entry = _catalog_entry(admin_client, "20HC")
        assert catalog_entry is not None
        assert catalog_entry["size"] == 20
        assert catalog_entry["type"] == "HC"
        assert catalog_entry["max_weight"] == 32
    finally:
        _cleanup(admin_client, companies)
        _delete_custom_container(admin_client)


def test_import_dates_and_prices(admin_client: httpx.Client) -> None:
    _cleanup(admin_client, ["XLSXEDGE"])
    try:
        response = _upload(admin_client, "02-dates-and-prices.xlsx")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["routesCount"] == "19"
        assert body["routesInsertedCount"] == "16"
        warning_text = _warning_text(body)
        assert "неподдерживаемый формат" in warning_text

        routes = _company_routes(admin_client, "XLSXEDGE")
        assert len(routes) == 16
        alpha_id = _point_id(admin_client, "Xlsx Alpha")
        beta_id = _point_id(admin_client, "Xlsx Beta")
        gamma_id = _point_id(admin_client, "Xlsx Gamma")
        assert any(
            route["start_point_id"] == alpha_id and route["end_point_id"] == beta_id
            and route["effective_from"].startswith("2030-12-31")
            and route["effective_to"].startswith("2030-01-01")
            for route in routes
        )
        assert any(
            route["start_point_id"] == alpha_id and route["end_point_id"] == beta_id
            and route["effective_from"].startswith("2031") for route in routes
        )
        empty_currency = [
            route for route in routes
            if route["start_point_id"] == alpha_id and route["end_point_id"] == beta_id
            and route["effective_from"].startswith("2031")
        ]
        detail = admin_client.get(f"/admin/api/db/route-segments/{empty_currency[0]['id']}")
        assert detail.status_code == 200, detail.text
        assert detail.json()["prices"][0]["currency"] == "USD"
        negative = [
            route for route in routes
            if route["start_point_id"] == gamma_id and route["end_point_id"] == alpha_id
            and route["effective_from"].startswith("2031")
        ]
        assert negative
        detail = admin_client.get(f"/admin/api/db/route-segments/{negative[0]['id']}")
        assert detail.status_code == 200, detail.text
        assert detail.json()["prices"][0]["value"] == -100.0
    finally:
        _cleanup(admin_client, ["XLSXEDGE"])


def test_import_warnings(admin_client: httpx.Client) -> None:
    _cleanup(admin_client, ["XLSXWARN"])
    try:
        response = _upload(admin_client, "03-warnings.xlsx")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["routesCount"] == "13"
        assert body["routesInsertedCount"] == "2"
        warning_text = _warning_text(body)
        assert "не заполнены обязательные столбцы" in warning_text
        assert "Не найден город или порт" in warning_text
        assert "Отсутствуют цены в маршруте" in warning_text
        assert "не прошли проверку синонимов" in warning_text

        assert len(_company_routes(admin_client, "XLSXWARN")) == 2
        synonyms = admin_client.get("/admin/api/db/point-synonyms").json()
        assert any(
            item["origin"] == "Xlsx Alpha" and item["apply_mode"] == "SEARCH"
            for item in synonyms
        )
        assert not any(
            item["origin"] == "Xlsx Beta" and item["apply_mode"] == "SEARCH"
            for item in synonyms
        )
    finally:
        _cleanup(admin_client, ["XLSXWARN"])


def test_import_points_nan_rejected(admin_client: httpx.Client) -> None:
    _cleanup(admin_client, ["XLSXFATAL"])
    try:
        response = _upload(admin_client, "04-points-nan.xlsx")
        assert response.status_code == 400, response.text
    finally:
        _cleanup(admin_client, ["XLSXFATAL"])


def test_import_price_comma_is_no_price(admin_client: httpx.Client) -> None:
    _cleanup(admin_client, ["XLSXFATAL"])
    try:
        response = _upload(admin_client, "05-price-comma.xlsx")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["routesInsertedCount"] == "0"
        assert "Отсутствуют цены" in _warning_text(body)
        assert "невалидные значения" in _warning_text(body)
    finally:
        _cleanup(admin_client, ["XLSXFATAL"])


def test_import_missing_column_drops_rows(admin_client: httpx.Client) -> None:
    _cleanup(admin_client, ["XLSXFATAL"])
    try:
        response = _upload(admin_client, "06-missing-column.xlsx")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["routesInsertedCount"] == "0"
        assert "не заполнены обязательные столбцы" in _warning_text(body)
    finally:
        _cleanup(admin_client, ["XLSXFATAL"])


def test_import_empty_columns(admin_client: httpx.Client) -> None:
    _cleanup(admin_client, ["XLSXFATAL"])
    try:
        response = _upload(admin_client, "07-empty-columns.xlsx")
        assert response.status_code == 200, response.text
        assert response.json()["routesInsertedCount"] == "1"
        assert len(_company_routes(admin_client, "XLSXFATAL")) == 1
    finally:
        _cleanup(admin_client, ["XLSXFATAL"])


def test_import_dropp_conversion_defaults_to_zero(admin_client: httpx.Client) -> None:
    _cleanup(admin_client, ["XLSXFATAL"])
    try:
        response = _upload(admin_client, "08-dropp-conversion.xlsx")
        assert response.status_code == 200, response.text
        assert response.json()["routesInsertedCount"] == "2"
        dropp = _company_dropp(admin_client, "XLSXFATAL")
        assert len(dropp) == 2
        assert all(item["conversation_percents"] == 0 for item in dropp)
    finally:
        _cleanup(admin_client, ["XLSXFATAL"])


def test_import_from_gsheets(admin_client: httpx.Client) -> None:
    url = os.getenv("LIVE_GSHEETS_URL", "").strip()
    if not url:
        pytest.skip("LIVE_GSHEETS_URL is not set")

    response = admin_client.post(
        "/admin/api/data/update-from-gsheets",
        params={
            "gsheets_url": url,
            "sea_routes_ws_name": os.getenv("LIVE_SEA_WS", "SEA"),
            "rail_routes_ws_name": os.getenv("LIVE_RAIL_WS", "RAIL"),
            "truck_routes_ws_name": os.getenv("LIVE_TRUCK_WS", "TRUCK"),
            "dropp_routes_ws_name": os.getenv("LIVE_DROPP_WS", "DROPP"),
            "points_ws_name": os.getenv("LIVE_POINTS_WS", "POINTS"),
            "services_ws_name": os.getenv("LIVE_SERVICES_WS", "SERVICES"),
            "synonyms_ws_name": os.getenv("LIVE_SYNONYMS_WS", "SYNONYMS"),
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert int(body["routesCount"]) > 0
    assert int(body["routesInsertedCount"]) >= 0


def test_import_empty_rail_sheet(admin_client: httpx.Client) -> None:
    _cleanup(admin_client, ["XLSXFATAL"])
    try:
        response = _upload(admin_client, "09-empty-rail.xlsx")
        assert response.status_code == 200, response.text
        assert response.json()["routesInsertedCount"] == "1"
        assert len(_company_routes(admin_client, "XLSXFATAL")) == 1
    finally:
        _cleanup(admin_client, ["XLSXFATAL"])
