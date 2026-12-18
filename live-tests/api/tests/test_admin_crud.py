from __future__ import annotations

import datetime
import uuid

import httpx


def _unique_id() -> str:
    return uuid.uuid4().hex[:8]


def _future_date_range() -> tuple[str, str]:
    offset = uuid.uuid4().int % 300
    start = datetime.date(2035, 1, 1) + datetime.timedelta(days=offset)
    end = start + datetime.timedelta(days=60)
    return start.isoformat(), end.isoformat()


def test_company_crud(admin_client: httpx.Client) -> None:
    name = f"Live CRUD Company {_unique_id()}"
    created = admin_client.post("/admin/api/db/companies", json={"name": name})
    assert created.status_code == 201
    company = created.json()
    assert company["name"] == name
    company_id = company["id"]

    fetched = admin_client.get(f"/admin/api/db/companies/{company_id}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == name

    listed = admin_client.get("/admin/api/db/companies", params={"q": name})
    assert listed.status_code == 200
    assert any(item["id"] == company_id for item in listed.json())

    renamed = f"{name} Updated"
    updated = admin_client.put(f"/admin/api/db/companies/{company_id}", json={"name": renamed})
    assert updated.status_code == 200
    assert updated.json()["name"] == renamed

    patched_name = f"{name} Patched"
    patched = admin_client.patch(f"/admin/api/db/companies/{company_id}", json={"name": patched_name})
    assert patched.status_code == 200
    assert patched.json()["name"] == patched_name

    deleted = admin_client.delete(f"/admin/api/db/companies/{company_id}")
    assert deleted.status_code == 204

    missing = admin_client.get(f"/admin/api/db/companies/{company_id}")
    assert missing.status_code == 404


def test_point_crud(admin_client: httpx.Client) -> None:
    suffix = _unique_id()
    payload = {
        "city": f"Live CRUD Point {suffix}",
        "country": "Live Country",
        "RU_city": f"Live CRUD Point Ru {suffix}",
        "RU_country": "Live Country Ru",
    }
    created = admin_client.post("/admin/api/db/points", json=payload)
    assert created.status_code == 201
    point = created.json()
    assert point["city"] == payload["city"]
    point_id = point["id"]

    fetched = admin_client.get(f"/admin/api/db/points/{point_id}")
    assert fetched.status_code == 200
    assert fetched.json()["country"] == "Live Country"

    listed = admin_client.get("/admin/api/db/points", params={"city": payload["city"]})
    assert listed.status_code == 200
    assert any(item["id"] == point_id for item in listed.json())

    updated_payload = {**payload, "country": "Updated Country"}
    updated = admin_client.put(f"/admin/api/db/points/{point_id}", json=updated_payload)
    assert updated.status_code == 200
    assert updated.json()["country"] == "Updated Country"

    patched = admin_client.patch(f"/admin/api/db/points/{point_id}", json={"city": f"Patched {suffix}"})
    assert patched.status_code == 200
    assert patched.json()["city"] == f"Patched {suffix}"

    deleted = admin_client.delete(f"/admin/api/db/points/{point_id}")
    assert deleted.status_code == 204
    assert admin_client.get(f"/admin/api/db/points/{point_id}").status_code == 404


def test_container_crud(admin_client: httpx.Client) -> None:
    suffix = _unique_id()
    payload = {
        "size": 40,
        "weight_from": 2,
        "weight_to": 25,
        "name": f"Live 40HC {suffix}",
        "type": "HC",
    }
    created = admin_client.post("/admin/api/db/containers", json=payload)
    assert created.status_code == 201
    container = created.json()
    assert container["type"] == "HC"
    container_id = container["id"]

    fetched = admin_client.get(f"/admin/api/db/containers/{container_id}")
    assert fetched.status_code == 200
    assert fetched.json()["size"] == 40

    listed = admin_client.get("/admin/api/db/containers", params={"size": 40, "type": "HC"})
    assert listed.status_code == 200
    assert any(item["id"] == container_id for item in listed.json())

    updated = admin_client.put(
        f"/admin/api/db/containers/{container_id}",
        json={**payload, "weight_to": 28},
    )
    assert updated.status_code == 200
    assert updated.json()["weight_to"] == 28

    patched = admin_client.patch(f"/admin/api/db/containers/{container_id}", json={"name": f"Patched {suffix}"})
    assert patched.status_code == 200
    assert patched.json()["name"] == f"Patched {suffix}"

    deleted = admin_client.delete(f"/admin/api/db/containers/{container_id}")
    assert deleted.status_code == 204
    assert admin_client.get(f"/admin/api/db/containers/{container_id}").status_code == 404


def test_service_crud(admin_client: httpx.Client) -> None:
    suffix = _unique_id()
    payload = {
        "name": f"Live CRUD Service {suffix}",
        "internal_name": f"live_crud_service_{suffix}",
        "description": "Live CRUD service description",
        "hint": "Hint",
        "mandatory": False,
        "default": True,
    }
    created = admin_client.post("/admin/api/db/services", json=payload)
    assert created.status_code == 201
    service = created.json()
    assert service["internal_name"] == payload["internal_name"]
    service_id = service["id"]

    fetched = admin_client.get(f"/admin/api/db/services/{service_id}")
    assert fetched.status_code == 200
    assert fetched.json()["hint"] == "Hint"

    listed = admin_client.get("/admin/api/db/services", params={"q": payload["name"]})
    assert listed.status_code == 200
    assert any(item["id"] == service_id for item in listed.json())

    updated = admin_client.put(
        f"/admin/api/db/services/{service_id}",
        json={**payload, "mandatory": True},
    )
    assert updated.status_code == 200
    assert updated.json()["mandatory"] is True

    patched = admin_client.patch(f"/admin/api/db/services/{service_id}", json={"description": "Patched"})
    assert patched.status_code == 200
    assert patched.json()["description"] == "Patched"

    deleted = admin_client.delete(f"/admin/api/db/services/{service_id}")
    assert deleted.status_code == 204
    assert admin_client.get(f"/admin/api/db/services/{service_id}").status_code == 404


def test_route_segment_crud(admin_client: httpx.Client, seeded_data: dict) -> None:
    effective_from, effective_to = _future_date_range()
    payload = {
        "company_id": seeded_data["company"]["id"],
        "start_point_id": seeded_data["start_point"]["id"],
        "end_point_id": seeded_data["end_point"]["id"],
        "dropp_off_point_id": None,
        "effective_from": effective_from,
        "effective_to": effective_to,
        "comment": f"Live CRUD route {_unique_id()}",
        "timetable": "weekly",
        "is_through": True,
        "type": "SEA",
        "container_transfer_terms": "FIFO",
        "container_shipment_terms": "FOR",
        "container_owner": "COC",
        "prices": [
            {
                "container_id": seeded_data["container"]["id"],
                "value": 1200.0,
                "currency": "USD",
                "conversation_percents": 0,
            }
        ],
        "services": [
            {
                "service_id": seeded_data["service"]["id"],
                "container_id": seeded_data["container"]["id"],
                "currency": "USD",
                "price": 120.0,
            }
        ],
    }
    created = admin_client.post("/admin/api/db/route-segments", json=payload)
    assert created.status_code == 201
    segment = created.json()
    assert segment["effective_from"] == effective_from
    assert len(segment["prices"]) == 1
    assert segment["prices"][0]["value"] == 1200.0
    assert len(segment["services"]) == 1
    segment_id = segment["id"]

    fetched = admin_client.get(f"/admin/api/db/route-segments/{segment_id}")
    assert fetched.status_code == 200
    assert fetched.json()["comment"] == payload["comment"]

    listed = admin_client.get(
        "/admin/api/db/route-segments",
        params={"company_id": seeded_data["company"]["id"], "type": "SEA"},
    )
    assert listed.status_code == 200
    assert any(item["id"] == segment_id for item in listed.json())

    patched = admin_client.patch(f"/admin/api/db/route-segments/{segment_id}", json={"comment": "Patched route"})
    assert patched.status_code == 200
    assert patched.json()["comment"] == "Patched route"

    stats = admin_client.get("/admin/api/db/route-segments/stats")
    assert stats.status_code == 200
    stats_body = stats.json()
    assert stats_body["total_segments"] >= 1
    assert "by_type" in stats_body
    assert "top_companies" in stats_body

    deleted = admin_client.delete(f"/admin/api/db/route-segments/{segment_id}")
    assert deleted.status_code == 204
    assert admin_client.get(f"/admin/api/db/route-segments/{segment_id}").status_code == 404


def test_drop_off_crud(admin_client: httpx.Client, seeded_data: dict) -> None:
    effective_from, effective_to = _future_date_range()
    payload = {
        "container_id": seeded_data["container"]["id"],
        "company_id": seeded_data["company"]["id"],
        "start_point_id": seeded_data["start_point"]["id"],
        "end_point_id": seeded_data["end_point"]["id"],
        "effective_from": effective_from,
        "effective_to": effective_to,
        "price": 75.0,
        "conversation_percents": 0,
        "currency": "USD",
    }
    created = admin_client.post("/admin/api/db/drop-off", json=payload)
    assert created.status_code == 201
    drop_off = created.json()
    assert drop_off["price"] == 75.0
    drop_off_id = drop_off["id"]

    fetched = admin_client.get(f"/admin/api/db/drop-off/{drop_off_id}")
    assert fetched.status_code == 200
    assert fetched.json()["currency"] == "USD"

    listed = admin_client.get(
        "/admin/api/db/drop-off",
        params={"company_id": seeded_data["company"]["id"]},
    )
    assert listed.status_code == 200
    assert any(item["id"] == drop_off_id for item in listed.json())

    patched = admin_client.patch(f"/admin/api/db/drop-off/{drop_off_id}", json={"price": 80.0})
    assert patched.status_code == 200
    assert patched.json()["price"] == 80.0

    deleted = admin_client.delete(f"/admin/api/db/drop-off/{drop_off_id}")
    assert deleted.status_code == 204
    assert admin_client.get(f"/admin/api/db/drop-off/{drop_off_id}").status_code == 404


def test_point_synonym_crud(admin_client: httpx.Client) -> None:
    suffix = _unique_id()
    payload = {
        "lang": "EN",
        "origin": f"Live CRUD Origin {suffix}",
        "synonyms": [f"Live Alias A {suffix}", f"Live Alias B {suffix}"],
        "apply_mode": "SEARCH",
    }
    created = admin_client.post("/admin/api/db/point-synonyms", json=payload)
    assert created.status_code == 201
    synonym = created.json()
    assert synonym["origin"] == payload["origin"]
    assert synonym["synonyms"] == payload["synonyms"]
    synonym_id = synonym["id"]

    duplicate = admin_client.post("/admin/api/db/point-synonyms", json=payload)
    assert duplicate.status_code == 409

    fetched = admin_client.get(f"/admin/api/db/point-synonyms/{synonym_id}")
    assert fetched.status_code == 200
    assert fetched.json()["apply_mode"] == "SEARCH"

    listed = admin_client.get("/admin/api/db/point-synonyms")
    assert listed.status_code == 200
    assert any(item["id"] == synonym_id for item in listed.json())

    patched = admin_client.patch(
        f"/admin/api/db/point-synonyms/{synonym_id}",
        json={"synonyms": [f"Live Alias C {suffix}"]},
    )
    assert patched.status_code == 200
    assert patched.json()["synonyms"] == [f"Live Alias C {suffix}"]

    null_patch = admin_client.patch(
        f"/admin/api/db/point-synonyms/{synonym_id}",
        json={"origin": None},
    )
    assert null_patch.status_code == 422

    deleted = admin_client.delete(f"/admin/api/db/point-synonyms/{synonym_id}")
    assert deleted.status_code == 204
    assert admin_client.get(f"/admin/api/db/point-synonyms/{synonym_id}").status_code == 404
