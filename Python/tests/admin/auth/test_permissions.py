from types import SimpleNamespace

from fastapi import HTTPException
from starlette.requests import Request

import bcrypt
import pytest


class FakeAuthorize:
    def __init__(self, claims=None):
        self.claims = claims or {}
        self.jwt_required_calls = 0

    def jwt_required(self):
        self.jwt_required_calls += 1

    def get_jwt_subject(self):
        return self.claims.get("sub")

    def get_raw_jwt(self):
        return self.claims


def _request(api_key=None):
    headers = [(b"x-api-key", api_key.encode("utf-8"))] if api_key else []
    return Request({"type": "http", "headers": headers})


def _hash_password(password):
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


async def _seed_user(
    sqlite_db, settings, login, role_slug, password=None, api_key=None, is_active=True, token_version=0
):
    from shared.orm.user import UserModel
    from shared.repositories.user import ensure_system_roles, get_role_by_slug
    from shared.security import AUTH_METHOD_API_KEY, AUTH_METHOD_PASSWORD, hash_api_key

    async with sqlite_db.session_context() as session:
        await ensure_system_roles(session)
        role = await get_role_by_slug(session, role_slug)
        user = UserModel(
            login=login,
            password_hash=_hash_password(password) if password else None,
            auth_method=AUTH_METHOD_API_KEY if api_key else AUTH_METHOD_PASSWORD,
            api_key_hash=hash_api_key(api_key, settings.authjwt_secret_key) if api_key else None,
            role_id=role.id,
            is_active=is_active,
            token_version=token_version,
        )
        session.add(user)
        await session.flush()
        return user.id


@pytest.mark.asyncio
async def test_principal_by_api_key(sqlite_db):
    from entrypoints.admin.dependencies.auth import get_principal
    from shared.config import get_settings

    settings = get_settings()
    await _seed_user(sqlite_db, settings, "manager1", "manager", api_key="manager-key-value")

    fake = FakeAuthorize()
    principal = await get_principal(_request("manager-key-value"), fake, sqlite_db, settings)

    assert principal.role_slug == "manager"
    assert principal.auth_method == "api_key"
    assert "data.write" in principal.permissions
    assert "settings.write" not in principal.permissions
    assert fake.jwt_required_calls == 0


@pytest.mark.asyncio
async def test_invalid_api_key_does_not_fall_back_to_jwt(sqlite_db):
    from entrypoints.admin.dependencies.auth import get_principal
    from shared.config import get_settings

    settings = get_settings()
    user_id = await _seed_user(sqlite_db, settings, "admin1", "admin", password="admin-password")
    fake = FakeAuthorize(claims={"uid": user_id, "token_version": 0})

    with pytest.raises(HTTPException) as exc:
        await get_principal(_request("wrong-key"), fake, sqlite_db, settings)
    assert exc.value.status_code == 401
    assert fake.jwt_required_calls == 0


@pytest.mark.asyncio
async def test_principal_by_jwt_and_stale_token_version(sqlite_db):
    from entrypoints.admin.dependencies.auth import get_principal
    from shared.config import get_settings

    settings = get_settings()
    user_id = await _seed_user(sqlite_db, settings, "user1", "user", password="user-password", token_version=2)

    fake = FakeAuthorize(claims={"uid": user_id, "sub": "user1", "token_version": 2})
    principal = await get_principal(_request(), fake, sqlite_db, settings)
    assert principal.permissions == frozenset({"calculator.access"})

    stale = FakeAuthorize(claims={"uid": user_id, "sub": "user1", "token_version": 1})
    with pytest.raises(HTTPException) as exc:
        await get_principal(_request(), stale, sqlite_db, settings)
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_inactive_api_user_rejected(sqlite_db):
    from entrypoints.admin.dependencies.auth import get_principal
    from shared.config import get_settings

    settings = get_settings()
    await _seed_user(sqlite_db, settings, "off1", "user", api_key="off-key-value", is_active=False)

    with pytest.raises(HTTPException) as exc:
        await get_principal(_request("off-key-value"), FakeAuthorize(), sqlite_db, settings)
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_require_permission_allows_admin_and_denies_manager(sqlite_db):
    from entrypoints.admin.dependencies.auth import get_principal, require_permission
    from shared.config import get_settings

    settings = get_settings()
    await _seed_user(sqlite_db, settings, "root", "admin", api_key="root-key-value")
    await _seed_user(sqlite_db, settings, "mgr", "manager", api_key="mgr-key-value")

    admin = await get_principal(_request("root-key-value"), FakeAuthorize(), sqlite_db, settings)
    manager = await get_principal(_request("mgr-key-value"), FakeAuthorize(), sqlite_db, settings)

    dependency = require_permission("settings.write")
    assert await dependency(admin) is admin
    with pytest.raises(HTTPException) as exc:
        await dependency(manager)
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_disabled_auth_check_returns_synthetic_admin(sqlite_db):
    from entrypoints.admin.dependencies.auth import get_principal
    from shared.security import ALL_PERMISSION_CODES

    disabled = SimpleNamespace(DISABLE_ADMIN_AUTH_CHECK=True, authjwt_secret_key="secret")
    principal = await get_principal(_request(), FakeAuthorize(), sqlite_db, disabled)
    assert principal.permissions == ALL_PERMISSION_CODES


def _route_permissions(router, path, method):
    from shared.security import ALL_PERMISSION_CODES

    for route in router.routes:
        if route.path != path or method.upper() not in getattr(route, "methods", set()):
            continue
        found = []
        for dep in route.dependant.dependencies:
            closure = getattr(dep.call, "__closure__", None) or ()
            for cell in closure:
                value = cell.cell_contents
                if isinstance(value, str) and value in ALL_PERMISSION_CODES:
                    found.append(value)
        return found
    raise AssertionError(f"route not found: {method} {path}")


def test_admin_endpoint_permission_mapping():
    from entrypoints.admin.api.cache_policies import router as cache_router
    from entrypoints.admin.api.data_browser import router as data_router
    from entrypoints.admin.api.data_manager import router as manager_router
    from entrypoints.admin.api.demo_guests import router as demo_router
    from entrypoints.admin.api.routes_loading import router as loading_router

    assert _route_permissions(data_router, "/db/companies", "GET") == ["data.read"]
    assert _route_permissions(data_router, "/db/companies", "POST") == ["data.write"]
    assert _route_permissions(data_router, "/db/settings", "GET") == ["settings.read"]
    assert _route_permissions(data_router, "/db/settings", "POST") == ["settings.write"]
    assert _route_permissions(demo_router, "/demo-guests", "GET") == ["demo.read"]
    assert _route_permissions(demo_router, "/demo-guests", "POST") == ["demo.write"]
    assert _route_permissions(cache_router, "/cache/policies", "GET") == ["cache.read"]
    assert _route_permissions(cache_router, "/cache/policies/{policy_id}", "PATCH") == ["cache.write"]
    assert _route_permissions(cache_router, "/cache/policies/invalidate", "POST") == ["cache.invalidate"]
    assert _route_permissions(manager_router, "/db/data", "GET") == ["db.dump"]
    assert _route_permissions(manager_router, "/db/data", "DELETE") == ["db.erase"]
    assert _route_permissions(loading_router, "/data/update-from-gsheets", "POST") == ["data.import"]
    assert _route_permissions(loading_router, "/data/update-from-gsheets-with-custom-fields", "POST") == ["data.import"]
