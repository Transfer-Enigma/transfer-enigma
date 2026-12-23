import httpx


def test_me_requires_authentication(anonymous_client: httpx.Client) -> None:
    response = anonymous_client.get("/api/user/me")
    assert response.status_code == 401


def test_admin_api_requires_authentication(anonymous_client: httpx.Client) -> None:
    response = anonymous_client.get("/admin/api/db/companies")
    assert response.status_code == 401


def test_login_rejects_invalid_password(anonymous_client: httpx.Client, admin_credentials: tuple[str, str]) -> None:
    login, _ = admin_credentials
    response = anonymous_client.post(
        "/api/user/login",
        json={"login": login, "password": "definitely-wrong-password"},
    )
    assert response.status_code == 401


def test_login_refresh_logout_flow(base_url: str, admin_credentials: tuple[str, str]) -> None:
    login, password = admin_credentials

    with httpx.Client(base_url=base_url, timeout=60.0) as client:
        login_response = client.post("/api/user/login", json={"login": login, "password": password})
        assert login_response.status_code == 200
        assert login_response.json()["status"] == "OK"
        assert len(client.cookies) > 0

        me_response = client.get("/api/user/me")
        assert me_response.status_code == 200
        assert me_response.json()["username"] == login
        assert me_response.json()["role"] == "admin"
        assert "settings.write" in me_response.json()["permissions"]
        assert "users.write" in me_response.json()["permissions"]

        refresh_response = client.post("/api/user/token/refresh")
        assert refresh_response.status_code == 200
        assert refresh_response.json()["status"] == "OK"

        admin_response = client.get("/admin/api/db/companies")
        assert admin_response.status_code == 200

        logout_response = client.delete("/api/user/logout")
        assert logout_response.status_code == 200

        after_logout = client.get("/api/user/me")
        assert after_logout.status_code == 401


def test_demo_validation_requires_known_guest(
    anonymous_client: httpx.Client,
    seeded_data: dict,
    run_id: str,
) -> None:
    no_header = anonymous_client.post("/api/v2/demo/validate")
    assert no_header.status_code == 401

    unknown_guest = anonymous_client.post(
        "/api/v2/demo/validate",
        headers={"X-Demo-User-UID": f"unknown-guest-{run_id}"},
    )
    assert unknown_guest.status_code == 401

    known_guest = anonymous_client.post(
        "/api/v2/demo/validate",
        headers={"X-Demo-User-UID": seeded_data["demo_guest"]["uid"]},
    )
    assert known_guest.status_code == 200
    assert known_guest.json() == {"status": "OK"}


def test_demo_feature_flags_for_guest_and_authenticated_user(
    anonymous_client: httpx.Client,
    admin_client: httpx.Client,
    seeded_data: dict,
) -> None:
    guest_response = anonymous_client.get(
        "/api/v2/demo/feature-flags",
        headers={"X-Demo-User-UID": seeded_data["demo_guest"]["uid"]},
    )
    assert guest_response.status_code == 200
    assert isinstance(guest_response.json()["blurred_fields"], list)

    authenticated_response = admin_client.get("/api/v2/demo/feature-flags")
    assert authenticated_response.status_code == 200
    assert authenticated_response.json() == {"blurred_fields": []}
