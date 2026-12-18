from unittest.mock import AsyncMock, MagicMock, patch

import pytest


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

        # A sync mock: request_auth calls jwt_required() without awaiting it.
        mock_auth = MagicMock()
        settings = AsyncMock()
        settings.DISABLE_USER_AUTH_CHECK = False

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
