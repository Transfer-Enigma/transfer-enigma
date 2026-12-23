from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

import bcrypt
import pytest


async def _seed_user(sqlite_db, login, role_slug="user", permissions=None, password="some-password", api_key=None):
    from shared.orm.role import RoleModel
    from shared.orm.user import UserModel
    from shared.repositories.user import ensure_system_roles, get_role_by_slug
    from shared.security import AUTH_METHOD_API_KEY, AUTH_METHOD_PASSWORD, hash_api_key

    async with sqlite_db.session_context() as session:
        await ensure_system_roles(session)
        role = await get_role_by_slug(session, role_slug)
        if role is None:
            role = RoleModel(slug=role_slug, name=role_slug.title(), is_system=False, permissions=permissions or [])
            session.add(role)
            await session.flush()
        user = UserModel(
            login=login,
            password_hash=bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
            if password
            else None,
            auth_method=AUTH_METHOD_API_KEY if api_key else AUTH_METHOD_PASSWORD,
            api_key_hash=hash_api_key(api_key, "test-secret-key") if api_key else None,
            role_id=role.id,
            token_version=0,
        )
        session.add(user)
        await session.flush()
        return user.id


def _settings(disabled):
    return SimpleNamespace(DISABLE_USER_AUTH_CHECK=disabled, authjwt_secret_key="test-secret-key")


def _request_with_headers(headers):
    mock_request = AsyncMock()
    mock_request.headers.get = lambda key, default=None: headers.get(key, default)
    return mock_request


@pytest.mark.asyncio
async def test_get_auth_context_with_demo_header(sqlite_db):
    from entrypoints.user.dependencies.auth_context import get_auth_context

    demo_guest = AsyncMock()
    demo_guest.sea_profit = 50.0
    demo_guest.sea_profit_currency = "USD"
    demo_guest.rail_profit = 30.0
    demo_guest.rail_profit_currency = "USD"

    with (
        patch("entrypoints.user.dependencies.auth_context.get_demo_guest_by_uid", return_value=demo_guest),
        patch("entrypoints.user.dependencies.auth_context.get_database", return_value=sqlite_db),
    ):
        mock_request = AsyncMock()
        mock_request.headers.get = lambda key, default=None: "demo-uid-123" if key == "X-Demo-User-UID" else default

        mock_auth = AsyncMock()
        settings = AsyncMock()
        settings.DISABLE_USER_AUTH_CHECK = True

        result = await get_auth_context(
            request=mock_request,
            authorization=mock_auth,
            db=sqlite_db,
            settings=settings,
        )

    assert result.is_demo is True
    assert result.demo_uid == "demo-uid-123"
    assert result.sea_profit == 50.0
    assert result.rail_profit == 30.0


@pytest.mark.asyncio
async def test_get_auth_context_without_demo_header(sqlite_db):
    from entrypoints.user.dependencies.auth_context import get_auth_context

    with (
        patch("entrypoints.user.dependencies.auth_context.request_auth", return_value=None),
    ):
        mock_request = AsyncMock()
        mock_request.headers.get = lambda key, default=None: None

        mock_auth = AsyncMock()
        settings = AsyncMock()
        settings.DISABLE_USER_AUTH_CHECK = True

        result = await get_auth_context(
            request=mock_request,
            authorization=mock_auth,
            db=sqlite_db,
            settings=settings,
        )

    assert result.is_demo is False
    assert result.demo_uid is None
    assert result.sea_profit == 0.0
    assert result.rail_profit == 0.0


@pytest.mark.asyncio
async def test_get_auth_context_invalid_demo_uid(sqlite_db):
    from entrypoints.user.dependencies.auth_context import get_auth_context

    with (
        patch("entrypoints.user.dependencies.auth_context.get_demo_guest_by_uid", return_value=None),
        patch("entrypoints.user.dependencies.auth_context.get_database", return_value=sqlite_db),
    ):
        mock_request = AsyncMock()
        mock_request.headers.get = lambda key, default=None: "invalid-uid" if key == "X-Demo-User-UID" else default

        mock_auth = AsyncMock()
        settings = AsyncMock()
        settings.DISABLE_USER_AUTH_CHECK = True

        result = await get_auth_context(
            request=mock_request,
            authorization=mock_auth,
            db=sqlite_db,
            settings=settings,
        )

    assert result.is_demo is False
    assert result.demo_uid is None


@pytest.mark.asyncio
async def test_get_auth_context_invalid_demo_uid_falls_through_to_jwt(sqlite_db):
    from entrypoints.user.dependencies.auth_context import get_auth_context

    with (
        patch("entrypoints.user.dependencies.auth_context.get_demo_guest_by_uid", return_value=None),
        patch("entrypoints.user.dependencies.auth_context.get_database", return_value=sqlite_db),
    ):
        mock_request = AsyncMock()
        mock_request.headers.get = lambda key, default=None: "invalid-uid" if key == "X-Demo-User-UID" else default

        user_id = await _seed_user(sqlite_db, "jwtuser")

        # A sync mock: request_auth calls jwt_required() without awaiting it.
        mock_auth = MagicMock()
        mock_auth.get_raw_jwt.return_value = {"uid": user_id, "token_version": 0}
        mock_auth.get_jwt_subject.return_value = "jwtuser"
        settings = _settings(disabled=False)

        result = await get_auth_context(
            request=mock_request,
            authorization=mock_auth,
            db=sqlite_db,
            settings=settings,
        )

    # Unknown demo UID must not downgrade to an anonymous context: the JWT
    # check runs instead (and would raise for a missing/invalid token).
    mock_auth.jwt_required.assert_called_once_with()
    assert result.is_demo is False
    assert result.demo_uid is None
    assert result.username == "jwtuser"
    assert result.role_slug == "user"
    assert result.auth_method == "password"


@pytest.mark.asyncio
async def test_valid_demo_takes_priority_over_api_key(sqlite_db):
    from entrypoints.user.dependencies.auth_context import get_auth_context

    demo_guest = AsyncMock()
    demo_guest.sea_profit = 10.0
    demo_guest.sea_profit_currency = "USD"
    demo_guest.rail_profit = 0.0
    demo_guest.rail_profit_currency = "USD"

    with patch("entrypoints.user.dependencies.auth_context.get_demo_guest_by_uid", return_value=demo_guest):
        result = await get_auth_context(
            request=_request_with_headers({"X-Demo-User-UID": "demo-uid-123", "X-API-Key": "wrong-key"}),
            authorization=MagicMock(),
            db=sqlite_db,
            settings=_settings(disabled=False),
        )

    assert result.is_demo is True
    assert result.auth_method == "demo"


@pytest.mark.asyncio
async def test_invalid_demo_falls_through_to_api_key(sqlite_db):
    from entrypoints.user.dependencies.auth_context import get_auth_context

    await _seed_user(sqlite_db, "svc", role_slug="manager", password=None, api_key="svc-key-value")

    with patch("entrypoints.user.dependencies.auth_context.get_demo_guest_by_uid", return_value=None):
        result = await get_auth_context(
            request=_request_with_headers({"X-Demo-User-UID": "unknown", "X-API-Key": "svc-key-value"}),
            authorization=MagicMock(),
            db=sqlite_db,
            settings=_settings(disabled=False),
        )

    assert result.is_demo is False
    assert result.username == "svc"
    assert result.auth_method == "api_key"
    assert "data.read" in result.permissions


@pytest.mark.asyncio
async def test_invalid_api_key_rejected_without_jwt_fallback(sqlite_db):
    from entrypoints.user.dependencies.auth_context import get_auth_context

    user_id = await _seed_user(sqlite_db, "jwtuser2")
    mock_auth = MagicMock()
    mock_auth.get_raw_jwt.return_value = {"uid": user_id, "token_version": 0}

    with pytest.raises(HTTPException) as exc:
        await get_auth_context(
            request=_request_with_headers({"X-API-Key": "wrong-key"}),
            authorization=mock_auth,
            db=sqlite_db,
            settings=_settings(disabled=False),
        )
    assert exc.value.status_code == 401
    mock_auth.jwt_required.assert_not_called()


@pytest.mark.asyncio
async def test_jwt_user_without_calculator_access_forbidden(sqlite_db):
    from entrypoints.user.dependencies.auth_context import get_auth_context

    user_id = await _seed_user(sqlite_db, "nocalc", role_slug="nocalc", permissions=["data.read"])
    mock_auth = MagicMock()
    mock_auth.get_raw_jwt.return_value = {"uid": user_id, "token_version": 0}
    mock_auth.get_jwt_subject.return_value = "nocalc"

    with pytest.raises(HTTPException) as exc:
        await get_auth_context(
            request=_request_with_headers({}),
            authorization=mock_auth,
            db=sqlite_db,
            settings=_settings(disabled=False),
        )
    assert exc.value.status_code == 403
