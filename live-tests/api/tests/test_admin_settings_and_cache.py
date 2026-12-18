from __future__ import annotations

import uuid

import httpx


def _unique_id() -> str:
    return uuid.uuid4().hex[:8]


def test_setting_crud(admin_client: httpx.Client) -> None:
    suffix = _unique_id()
    group = f"live-test-{suffix}"
    payload = {
        "group": group,
        "name": "live-setting",
        "description": "Live test setting",
        "value_type": "STRING",
        "value": "initial",
    }
    created = admin_client.post("/admin/api/db/settings", json=payload)
    assert created.status_code == 201
    setting = created.json()
    assert setting["value"] == "initial"
    setting_id = setting["id"]

    fetched = admin_client.get(f"/admin/api/db/settings/{setting_id}")
    assert fetched.status_code == 200
    assert fetched.json()["group"] == group

    listed = admin_client.get("/admin/api/db/settings", params={"group": group})
    assert listed.status_code == 200
    assert any(item["id"] == setting_id for item in listed.json())

    patched = admin_client.patch(f"/admin/api/db/settings/{setting_id}", json={"value": "patched"})
    assert patched.status_code == 200
    assert patched.json()["value"] == "patched"

    updated = admin_client.put(
        f"/admin/api/db/settings/{setting_id}",
        json={**payload, "value": "updated"},
    )
    assert updated.status_code == 200
    assert updated.json()["value"] == "updated"

    deleted = admin_client.delete(f"/admin/api/db/settings/{setting_id}")
    assert deleted.status_code == 204
    assert admin_client.get(f"/admin/api/db/settings/{setting_id}").status_code == 404


def test_demo_guest_crud(admin_client: httpx.Client) -> None:
    suffix = _unique_id()
    uid = f"live-crud-guest-{suffix}"
    payload = {
        "uid": uid,
        "sea_profit": 150,
        "sea_profit_currency": "USD",
        "rail_profit": 75,
        "rail_profit_currency": "USD",
    }
    created = admin_client.post("/admin/api/demo-guests", json=payload)
    assert created.status_code == 201
    guest = created.json()
    assert guest["uid"] == uid
    assert float(guest["sea_profit"]) == 150.0
    guest_id = guest["id"]

    duplicate = admin_client.post("/admin/api/demo-guests", json=payload)
    assert duplicate.status_code == 409

    listed = admin_client.get("/admin/api/demo-guests")
    assert listed.status_code == 200
    assert any(item["id"] == guest_id for item in listed.json())

    updated_payload = {
        **payload,
        "sea_profit": 200,
        "rail_profit_currency": "EUR",
    }
    updated = admin_client.put(f"/admin/api/demo-guests/{guest_id}", json=updated_payload)
    assert updated.status_code == 200
    assert float(updated.json()["sea_profit"]) == 200.0
    assert updated.json()["rail_profit_currency"] == "EUR"

    deleted = admin_client.delete(f"/admin/api/demo-guests/{guest_id}")
    assert deleted.status_code == 204

    remaining = admin_client.get("/admin/api/demo-guests")
    assert remaining.status_code == 200
    assert all(item["id"] != guest_id for item in remaining.json())


def test_cache_policies_list_patch_and_invalidate(admin_client: httpx.Client) -> None:
    listed = admin_client.get("/admin/api/cache/policies")
    assert listed.status_code == 200
    policies = listed.json()
    assert isinstance(policies, list)
    assert policies, "Cache policies are not seeded"

    policy = policies[0]
    policy_id = policy["id"]

    fetched = admin_client.get(f"/admin/api/cache/policies/{policy_id}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == policy_id

    entries = admin_client.get(f"/admin/api/cache/policies/{policy_id}/entries", params={"limit": 10})
    assert entries.status_code == 200
    entries_body = entries.json()
    assert entries_body["policy_id"] == policy_id
    assert "entries" in entries_body

    original_enabled = policy["enabled"]
    original_ttl = policy["ttl"]
    try:
        patched = admin_client.patch(
            f"/admin/api/cache/policies/{policy_id}",
            json={"enabled": not original_enabled, "ttl": original_ttl + 5},
        )
        assert patched.status_code == 200
        patched_body = patched.json()
        assert patched_body["enabled"] == (not original_enabled)
        assert patched_body["ttl"] == original_ttl + 5
    finally:
        restore = admin_client.patch(
            f"/admin/api/cache/policies/{policy_id}",
            json={"enabled": original_enabled, "ttl": original_ttl},
        )
        assert restore.status_code == 200

    invalidated_policy = admin_client.post(f"/admin/api/cache/policies/{policy_id}/invalidate")
    assert invalidated_policy.status_code == 200
    assert invalidated_policy.json()["deleted"] >= 0

    invalidated_all = admin_client.post("/admin/api/cache/policies/invalidate")
    assert invalidated_all.status_code == 200
    assert invalidated_all.json()["deleted"] >= 0


def test_database_dump_download(admin_client: httpx.Client) -> None:
    with admin_client.stream("GET", "/admin/api/db/data") as response:
        assert response.status_code == 200
        assert "attachment" in response.headers.get("content-disposition", "")


def test_import_endpoint_requires_authentication(anonymous_client: httpx.Client) -> None:
    response = anonymous_client.post("/admin/api/data/update-from-gsheets")
    assert response.status_code == 401
