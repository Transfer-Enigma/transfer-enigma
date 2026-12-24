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
        "containerType": "20DC",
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


def test_rates_endpoint_returns_usd_rate(admin_client: httpx.Client) -> None:
    response = admin_client.get("/api/v2/rates")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["rates"]["USD"] > 0
    assert body["updated_at"]


def test_demo_guest_profit_is_added_to_sea_price(
    anonymous_client: httpx.Client,
    admin_client: httpx.Client,
    seeded_data: dict,
    run_id: str,
) -> None:
    guest = admin_client.post(
        "/admin/api/demo-guests",
        json={
            "uid": f"live-profit-{run_id}",
            "sea_profit": 250,
            "sea_profit_currency": "USD",
            "rail_profit": 0,
            "rail_profit_currency": "USD",
        },
    )
    assert guest.status_code == 201, guest.text
    try:
        response = anonymous_client.post(
            "/api/v2/routes/calculate",
            json=_calculate_payload(seeded_data),
            headers={"X-Demo-User-UID": guest.json()["uid"]},
        )
        assert response.status_code == 200, response.text
        route_segment_id = seeded_data["route_segment"]["id"]
        matching = [
            route for route in response.json()["routes"]
            if route[0] and route[0][0]["id"] == route_segment_id
        ]
        assert matching
        assert matching[0][0][0]["prices"][0]["value"] == 1250.0
    finally:
        admin_client.delete(f"/admin/api/demo-guests/{guest.json()['id']}")


def test_feature_flag_sea_rail_toggle_controls_combined_route(
    admin_client: httpx.Client,
    seeded_data: dict,
    run_id: str,
) -> None:
    mid_point = admin_client.post(
        "/admin/api/db/points",
        json={
            "city": f"Live Mid {run_id}",
            "country": "MidCountry",
            "RU_city": f"Live Mid Ru {run_id}",
            "RU_country": "MidCountryRu",
        },
    )
    assert mid_point.status_code == 201, mid_point.text
    mid_point_id = mid_point.json()["id"]
    rail_route = admin_client.post(
        "/admin/api/db/route-segments",
        json={
            "company_id": seeded_data["company"]["id"],
            "start_point_id": mid_point_id,
            "end_point_id": seeded_data["end_point"]["id"],
            "dropp_off_point_id": None,
            "effective_from": "2030-01-01",
            "effective_to": "2030-12-31",
            "comment": "Live rail leg for feature flag test",
            "timetable": "daily",
            "is_through": True,
            "type": "RAIL",
            "container_transfer_terms": "FIFO",
            "container_shipment_terms": "FOR",
            "container_owner": "COC",
            "prices": [
                {
                    "container_id": seeded_data["container"]["id"],
                    "value": 300.0,
                    "currency": "USD",
                    "conversation_percents": 0,
                }
            ],
            "services": [],
        },
    )
    assert rail_route.status_code == 201, rail_route.text
    sea_leg = admin_client.post(
        "/admin/api/db/route-segments",
        json={
            "company_id": seeded_data["company"]["id"],
            "start_point_id": seeded_data["start_point"]["id"],
            "end_point_id": mid_point_id,
            "dropp_off_point_id": None,
            "effective_from": "2030-01-01",
            "effective_to": "2030-12-31",
            "comment": "Live sea leg for feature flag test",
            "timetable": "daily",
            "is_through": True,
            "type": "SEA",
            "container_transfer_terms": "FIFO",
            "container_shipment_terms": "FOR",
            "container_owner": "COC",
            "prices": [
                {
                    "container_id": seeded_data["container"]["id"],
                    "value": 100.0,
                    "currency": "USD",
                    "conversation_percents": 0,
                }
            ],
            "services": [],
        },
    )
    assert sea_leg.status_code == 201, sea_leg.text
    dropoff = admin_client.post(
        "/admin/api/db/drop-off",
        json={
            "container_id": seeded_data["container"]["id"],
            "company_id": seeded_data["company"]["id"],
            "start_point_id": mid_point_id,
            "end_point_id": seeded_data["end_point"]["id"],
            "effective_from": "2030-01-01",
            "effective_to": "2030-12-31",
            "price": 10.0,
            "conversation_percents": 0,
            "currency": "USD",
        },
    )
    assert dropoff.status_code == 201, dropoff.text

    settings = admin_client.get("/admin/api/db/settings", params={"group": "feature-flag"})
    assert settings.status_code == 200, settings.text
    flag = next(item for item in settings.json() if item["name"] == "sea-rail")
    original_value = flag["value"]

    def combined_routes() -> list:
        response = admin_client.post(
            "/api/v2/routes/calculate",
            json=_calculate_payload(seeded_data),
        )
        assert response.status_code == 200, response.text
        return [
            route for route in response.json()["routes"]
            if len(route[0]) == 2 and {segment["type"] for segment in route[0]} == {"SEA", "RAIL"}
        ]

    try:
        assert combined_routes()

        patched = admin_client.patch(
            f"/admin/api/db/settings/{flag['id']}",
            json={"value": "false"},
        )
        assert patched.status_code == 200, patched.text
        assert not combined_routes()
    finally:
        admin_client.patch(f"/admin/api/db/settings/{flag['id']}", json={"value": original_value})
        admin_client.delete(f"/admin/api/db/drop-off/{dropoff.json()['id']}")
        admin_client.delete(f"/admin/api/db/route-segments/{sea_leg.json()['id']}")
        admin_client.delete(f"/admin/api/db/route-segments/{rail_route.json()['id']}")
        admin_client.delete(f"/admin/api/db/points/{mid_point_id}")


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
