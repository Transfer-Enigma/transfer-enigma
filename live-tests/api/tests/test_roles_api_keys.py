import contextlib

import httpx

PASSWORD = "live-role-password"


def _role_id(admin_client: httpx.Client, slug: str) -> int:
    response = admin_client.get("/admin/api/roles")
    assert response.status_code == 200
    for role in response.json():
        if role["slug"] == slug:
            return role["id"]
    raise AssertionError(f"role not found: {slug}")


def _create_user(admin_client: httpx.Client, payload: dict) -> dict:
    response = admin_client.post("/admin/api/users", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _deactivate(admin_client: httpx.Client, user_id: int) -> None:
    with contextlib.suppress(Exception):
        admin_client.patch(f"/admin/api/users/{user_id}", json={"is_active": False})


def _login_client(base_url: str, login: str, password: str) -> httpx.Client:
    client = httpx.Client(base_url=base_url, timeout=60.0)
    response = client.post("/api/user/login", json={"login": login, "password": password})
    assert response.status_code == 200, response.text
    return client


def test_manager_permissions(base_url: str, admin_client: httpx.Client, run_id: str) -> None:
    login = f"live-mgr-{run_id}"
    user = _create_user(
        admin_client,
        {"login": login, "password": PASSWORD, "role_id": _role_id(admin_client, "manager")},
    )
    company_id = None
    try:
        with _login_client(base_url, login, PASSWORD) as client:
            me = client.get("/api/user/me")
            assert me.status_code == 200
            profile = me.json()
            assert profile["role"] == "manager"
            assert "data.write" in profile["permissions"]
            assert "db.erase" in profile["permissions"]
            assert "cache.invalidate" in profile["permissions"]
            assert "settings.write" not in profile["permissions"]
            assert "demo.write" not in profile["permissions"]
            assert "cache.write" not in profile["permissions"]

            assert client.get("/admin/api/db/companies").status_code == 200
            assert client.get("/admin/api/db/settings").status_code == 403
            assert client.get("/admin/api/demo-guests").status_code == 403

            policies = client.get("/admin/api/cache/policies")
            assert policies.status_code == 200
            policy_id = policies.json()[0]["id"]
            assert client.patch(f"/admin/api/cache/policies/{policy_id}", json={"ttl": 5}).status_code == 403
            assert client.post(f"/admin/api/cache/policies/{policy_id}/invalidate").status_code == 200

            created = client.post("/admin/api/db/companies", json={"name": f"Manager Company {run_id}"})
            assert created.status_code == 201
            company_id = created.json()["id"]
            assert client.delete(f"/admin/api/db/companies/{company_id}").status_code == 204
            company_id = None
    finally:
        if company_id is not None:
            with contextlib.suppress(Exception):
                admin_client.delete(f"/admin/api/db/companies/{company_id}")
        _deactivate(admin_client, user["id"])


def test_plain_user_has_calculator_only(base_url: str, admin_client: httpx.Client, run_id: str) -> None:
    login = f"live-user-{run_id}"
    user = _create_user(
        admin_client,
        {"login": login, "password": PASSWORD, "role_id": _role_id(admin_client, "user")},
    )
    try:
        with _login_client(base_url, login, PASSWORD) as client:
            me = client.get("/api/user/me")
            assert me.status_code == 200
            assert me.json()["role"] == "user"
            assert me.json()["permissions"] == ["calculator.access"]

            assert client.get("/admin/api/db/companies").status_code == 403
            departures = client.get("/api/v2/points/departures", params={"date": "2030-06-15"})
            assert departures.status_code == 200
    finally:
        _deactivate(admin_client, user["id"])


def test_api_key_lifecycle_and_permissions(
    anonymous_client: httpx.Client,
    admin_client: httpx.Client,
    run_id: str,
) -> None:
    slug = f"analyst-{run_id}"
    role_response = admin_client.post(
        "/admin/api/roles",
        json={"slug": slug, "name": "Analyst", "permissions": ["data.read", "calculator.access"]},
    )
    assert role_response.status_code == 201, role_response.text
    role = role_response.json()
    login = f"live-api-{run_id}"
    user = _create_user(
        admin_client,
        {"login": login, "auth_method": "api_key", "role_id": role["id"]},
    )
    api_key = user["api_key"]
    assert api_key
    try:
        me = anonymous_client.get("/api/user/me", headers={"X-API-Key": api_key})
        assert me.status_code == 200
        assert me.json()["username"] == login
        assert me.json()["role"] == slug
        assert me.json()["auth_method"] == "api_key"

        login_response = anonymous_client.post(
            "/api/user/login", json={"login": login, "password": api_key}
        )
        assert login_response.status_code == 401

        assert anonymous_client.get(
            "/admin/api/db/companies", headers={"X-API-Key": api_key}
        ).status_code == 200
        assert anonymous_client.post(
            "/admin/api/db/companies",
            json={"name": f"Forbidden {run_id}"},
            headers={"X-API-Key": api_key},
        ).status_code == 403

        # A bad key fails closed even with a valid admin cookie attached.
        assert admin_client.get(
            "/admin/api/db/companies", headers={"X-API-Key": "definitely-wrong"}
        ).status_code == 401

        rotated = admin_client.post(f"/admin/api/users/{user['id']}/api-key/rotate")
        assert rotated.status_code == 200, rotated.text
        new_key = rotated.json()["api_key"]
        assert anonymous_client.get(
            "/admin/api/db/companies", headers={"X-API-Key": api_key}
        ).status_code == 401
        assert anonymous_client.get(
            "/admin/api/db/companies", headers={"X-API-Key": new_key}
        ).status_code == 200

        revoked = admin_client.delete(f"/admin/api/users/{user['id']}/api-key")
        assert revoked.status_code == 204
        assert anonymous_client.get(
            "/admin/api/db/companies", headers={"X-API-Key": new_key}
        ).status_code == 401
    finally:
        _deactivate(admin_client, user["id"])
        with contextlib.suppress(Exception):
            admin_client.patch(
                f"/admin/api/users/{user['id']}",
                json={"role_id": _role_id(admin_client, "user")},
            )
            admin_client.delete(f"/admin/api/roles/{role['id']}")


def test_role_crud_guards(admin_client: httpx.Client, run_id: str) -> None:
    slug = f"temp-{run_id}"
    created = admin_client.post(
        "/admin/api/roles",
        json={"slug": slug, "name": "Temporary", "permissions": ["data.read"]},
    )
    assert created.status_code == 201, created.text
    role = created.json()

    patched = admin_client.patch(f"/admin/api/roles/{role['id']}", json={"name": "Renamed"})
    assert patched.status_code == 200
    assert patched.json()["name"] == "Renamed"

    assert admin_client.delete(f"/admin/api/roles/{_role_id(admin_client, 'manager')}").status_code == 409
    assert admin_client.delete(f"/admin/api/roles/{role['id']}").status_code == 204
