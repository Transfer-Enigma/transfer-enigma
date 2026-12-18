from __future__ import annotations

import json

import httpx


def _calculate_payload(seeded_data: dict, **overrides: object) -> dict:
    payload: dict[str, object] = {
        "dispatchDate": "2030-06-15",
        "departureInternalIds": [seeded_data["start_point"]["id"]],
        "destinationInternalIds": [seeded_data["end_point"]["id"]],
        "departureExternalIds": [],
        "destinationExternalIds": [],
        "cargoWeight": 10,
        "containerType": 20,
        "headTruck": False,
        "tailTruck": False,
    }
    payload.update(overrides)
    return payload


def _parse_sse_events(lines: list[str]) -> list[dict[str, str]]:
    events: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for line in lines:
        if not line:
            if current:
                events.append(current)
                current = {}
            continue
        if line.startswith(":"):
            continue
        field, separator, value = line.partition(":")
        if not separator:
            current[field] = ""
            continue
        if value.startswith(" "):
            value = value[1:]
        current[field] = value
    if current:
        events.append(current)
    return events


def test_user_points_require_authentication(anonymous_client: httpx.Client, seeded_data: dict) -> None:
    departures = anonymous_client.get("/api/v2/points/departures", params={"date": "2030-06-15"})
    assert departures.status_code == 401

    routes = anonymous_client.post(
        "/api/v2/routes/calculate",
        json=_calculate_payload(seeded_data),
    )
    assert routes.status_code == 401


def test_v2_departures_include_seeded_point(admin_client: httpx.Client, seeded_data: dict) -> None:
    response = admin_client.get("/api/v2/points/departures", params={"date": "2030-06-15"})
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body["errors"], list)
    matching = [item for item in body["data"] if seeded_data["start_point"]["id"] in item["ids"]]
    assert matching, f"Seeded departure point is missing: {body['data']}"
    point = matching[0]
    assert point["translates"]["ru"]["name"] == seeded_data["start_point"]["RU_city"]
    assert point["translates"]["en"]["name"] == seeded_data["start_point"]["city"]


def test_v2_destinations_include_seeded_point(admin_client: httpx.Client, seeded_data: dict) -> None:
    response = admin_client.get(
        "/api/v2/points/destinations",
        params={
            "date": "2030-06-15",
            "departure_point_ids": f"I{seeded_data['start_point']['id']}",
        },
    )
    assert response.status_code == 200
    body = response.json()
    matching = [item for item in body["data"] if seeded_data["end_point"]["id"] in item["ids"]]
    assert matching, f"Seeded destination point is missing: {body['data']}"


def test_v2_truck_points_endpoints(admin_client: httpx.Client) -> None:
    departures = admin_client.get("/api/v2/points/truck-departures", params={"date": "2030-06-15"})
    assert departures.status_code == 200
    assert "data" in departures.json()

    destinations = admin_client.get(
        "/api/v2/points/truck-destinations",
        params={
            "date": "2030-06-15",
            "departure_point_ids": "I1",
        },
    )
    assert destinations.status_code == 200
    assert "data" in destinations.json()


def test_v3_points_merge_and_synonyms(admin_client: httpx.Client, seeded_data: dict) -> None:
    synonyms = admin_client.get("/api/v3/points/synonyms")
    assert synonyms.status_code == 200
    synonyms_body = synonyms.json()
    assert any(
        item["origin"].casefold() == seeded_data["synonym"]["origin"].casefold()
        for item in synonyms_body
    )

    departures = admin_client.get("/api/v3/points/departures", params={"date": "2030-06-15"})
    assert departures.status_code == 200
    matching = [
        item
        for item in departures.json()["data"]
        if seeded_data["start_point"]["id"] in item["ids"]
    ]
    assert matching
    assert "origin" in matching[0]
    assert "synonyms" in matching[0]

    destinations = admin_client.get(
        "/api/v3/points/destinations",
        params={
            "date": "2030-06-15",
            "departure_point_ids": f"I{seeded_data['start_point']['id']}",
        },
    )
    assert destinations.status_code == 200
    destination_ids = [item["ids"] for item in destinations.json()["data"]]
    assert any(seeded_data["end_point"]["id"] in ids for ids in destination_ids)


def test_v2_calculate_returns_seeded_route(admin_client: httpx.Client, seeded_data: dict) -> None:
    response = admin_client.post(
        "/api/v2/routes/calculate",
        json=_calculate_payload(seeded_data),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["errors"] == []
    assert body["routes"], "Expected at least one calculated route"

    route_segment_id = seeded_data["route_segment"]["id"]
    matching = [
        route for route in body["routes"]
        if route[0] and route[0][0]["id"] == route_segment_id
    ]
    assert matching, f"Seeded route is missing: {body['routes']}"

    segments, drop, may_be_invalid, services = matching[0]
    assert drop is None
    assert may_be_invalid is False
    assert len(segments) == 1
    segment = segments[0]
    assert segment["company"] == seeded_data["company"]["name"]
    assert segment["type"] == "SEA"
    assert segment["startPointName"] == seeded_data["start_point"]["RU_city"]
    assert segment["endPointName"] == seeded_data["end_point"]["RU_city"]
    assert segment["prices"][0]["value"] == 1000.0
    assert segment["prices"][0]["currency"] == "USD"
    assert any(service["name"] == seeded_data["service"]["name"] for service in services)


def test_v2_calculate_demo_guest_without_auth(anonymous_client: httpx.Client, seeded_data: dict) -> None:
    response = anonymous_client.post(
        "/api/v2/routes/calculate",
        json=_calculate_payload(seeded_data),
        headers={"X-Demo-User-UID": seeded_data["demo_guest"]["uid"]},
    )
    assert response.status_code == 200
    body = response.json()
    route_segment_id = seeded_data["route_segment"]["id"]
    matching = [
        route for route in body["routes"]
        if route[0] and route[0][0]["id"] == route_segment_id
    ]
    assert matching
    segments = matching[0][0]
    assert segments[0]["company"] is None
    assert segments[0]["prices"][0]["value"] == 1000.0


def test_v2_calculate_rejects_unknown_demo_guest(anonymous_client: httpx.Client, seeded_data: dict) -> None:
    response = anonymous_client.post(
        "/api/v2/routes/calculate",
        json=_calculate_payload(seeded_data),
        headers={"X-Demo-User-UID": "unknown-live-guest"},
    )
    assert response.status_code == 401


def test_v2_calculate_filters_by_effective_date(admin_client: httpx.Client, seeded_data: dict) -> None:
    response = admin_client.post(
        "/api/v2/routes/calculate",
        json=_calculate_payload(seeded_data, dispatchDate="2029-06-15"),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["routes"] == []
    assert body["errors"] == []


def test_v2_calculate_validates_payload(admin_client: httpx.Client) -> None:
    response = admin_client.post("/api/v2/routes/calculate", json={})
    assert response.status_code == 422


def test_v3_calculate_streams_sse_events(admin_client: httpx.Client, seeded_data: dict) -> None:
    route_segment_id = seeded_data["route_segment"]["id"]
    with admin_client.stream(
        "POST",
        "/api/v3/routes/calculate",
        json=_calculate_payload(seeded_data),
    ) as response:
        assert response.status_code == 200
        lines = list(response.iter_lines())

    events = _parse_sse_events(lines)
    route_events = [event for event in events if event.get("event") == "route"]
    assert route_events, f"No route SSE events received: {events}"
    assert _parse_sse_events(lines)[0]["id"] == "0"

    route_data = json.loads(route_events[0]["data"])
    assert route_data["segments"][0]["id"] == route_segment_id
    assert route_data["segments"][0]["company"] == seeded_data["company"]["name"]
    assert route_data["segments"][0]["prices"][0]["value"] == 1000.0


def test_v3_calculate_streams_demo_route_without_auth(
    anonymous_client: httpx.Client,
    seeded_data: dict,
) -> None:
    with anonymous_client.stream(
        "POST",
        "/api/v3/routes/calculate",
        json=_calculate_payload(seeded_data),
        headers={"X-Demo-User-UID": seeded_data["demo_guest"]["uid"]},
    ) as response:
        assert response.status_code == 200
        lines = list(response.iter_lines())

    events = [event for event in _parse_sse_events(lines) if event.get("event") == "route"]
    assert events
    route_data = json.loads(events[0]["data"])
    assert route_data["segments"][0]["company"] is None
