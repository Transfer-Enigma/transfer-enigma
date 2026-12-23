from types import SimpleNamespace

from fastapi import HTTPException

import bcrypt
import pytest


class FakeAuthorize:
    def __init__(self, claims=None):
        self.claims = claims or {}
        self.access_claims = None
        self.jwt_required_calls = 0
        self._response = SimpleNamespace(headers={})

    def create_access_token(self, subject, user_claims=None):
        self.access_claims = user_claims
        return "access-token"

    def create_refresh_token(self, subject, user_claims=None):
        return "refresh-token"

    def set_access_cookies(self, token):
        pass

    def set_refresh_cookies(self, token):
        pass

    def jwt_required(self):
        self.jwt_required_calls += 1

    def jwt_refresh_token_required(self):
        pass

    def get_jwt_subject(self):
        return self.claims.get("sub")

    def get_raw_jwt(self):
        return self.claims


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


async def _seed_user(sqlite_db, login, role_slug="user", password=None, api_key=None, token_version=0):
    from entrypoints.auth.main import get_settings
    from shared.orm.user import UserModel
    from shared.repositories.user import ensure_system_roles, get_role_by_slug
    from shared.security import AUTH_METHOD_API_KEY, AUTH_METHOD_PASSWORD, hash_api_key

    settings = get_settings()
    async with sqlite_db.session_context() as session:
        await ensure_system_roles(session)
        role = await get_role_by_slug(session, role_slug)
        user = UserModel(
            login=login,
            password_hash=_hash_password(password) if password else None,
            auth_method=AUTH_METHOD_API_KEY if api_key else AUTH_METHOD_PASSWORD,
            api_key_hash=hash_api_key(api_key, settings.authjwt_secret_key) if api_key else None,
            api_key_hint=api_key[-4:] if api_key else None,
            role_id=role.id,
            token_version=token_version,
        )
        session.add(user)
        await session.flush()
        return user.id


@pytest.mark.asyncio
async def test_login_does_not_fall_back_to_env_admin(sqlite_db):
    from entrypoints.auth.main import User, get_settings, login

    settings = get_settings()
    with pytest.raises(HTTPException) as exc:
        await login(
            User(login=settings.admin_login, password=settings.admin_password),
            FakeAuthorize(),
            sqlite_db,
            settings,
        )
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_login_password_user_sets_claims(sqlite_db):
    from entrypoints.auth.main import User, get_settings, login

    settings = get_settings()
    user_id = await _seed_user(sqlite_db, "alice", password="alice-password", token_version=3)

    fake = FakeAuthorize()
    response = await login(User(login="alice", password="alice-password"), fake, sqlite_db, settings)

    assert response.status_code == 200
    assert fake.access_claims["uid"] == user_id
    assert fake.access_claims["role_slug"] == "user"
    assert fake.access_claims["token_version"] == 3


@pytest.mark.asyncio
async def test_login_rejects_api_key_user_and_wrong_password(sqlite_db):
    from entrypoints.auth.main import User, get_settings, login

    settings = get_settings()
    await _seed_user(sqlite_db, "service", api_key="test-api-key-value")
    await _seed_user(sqlite_db, "bob", password="bob-password")

    with pytest.raises(HTTPException) as exc:
        await login(User(login="service", password="test-api-key-value"), FakeAuthorize(), sqlite_db, settings)
    assert exc.value.status_code == 401

    with pytest.raises(HTTPException) as exc:
        await login(User(login="bob", password="wrong"), FakeAuthorize(), sqlite_db, settings)
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_refresh_rejects_stale_token_version(sqlite_db):
    from entrypoints.auth.main import get_settings, refresh

    settings = get_settings()
    user_id = await _seed_user(sqlite_db, "carol", password="carol-password", token_version=2)
    fake = FakeAuthorize(claims={"uid": user_id, "sub": "carol", "token_version": 1})

    with pytest.raises(HTTPException) as exc:
        await refresh(fake, sqlite_db, settings)
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_me_by_api_key_and_invalid_key_does_not_fall_back_to_jwt(sqlite_db):
    from entrypoints.auth.main import get_settings, me

    settings = get_settings()
    user_id = await _seed_user(sqlite_db, "reporting", role_slug="manager", api_key="reporting-key-value")
    fake = FakeAuthorize(claims={"uid": user_id, "token_version": 0})

    profile = await me(fake, sqlite_db, settings, api_key="reporting-key-value")
    assert profile["username"] == "reporting"
    assert profile["role"] == "manager"
    assert profile["auth_method"] == "api_key"
    assert "db.erase" in profile["permissions"]
    assert "settings.write" not in profile["permissions"]

    with pytest.raises(HTTPException) as exc:
        await me(fake, sqlite_db, settings, api_key="wrong-key")
    assert exc.value.status_code == 401
    assert fake.jwt_required_calls == 0


@pytest.mark.asyncio
async def test_me_by_jwt_requires_current_token_version(sqlite_db):
    from entrypoints.auth.main import get_settings, me

    settings = get_settings()
    user_id = await _seed_user(sqlite_db, "dave", password="dave-password", token_version=0)

    fake = FakeAuthorize(claims={"uid": user_id, "sub": "dave", "token_version": 0})
    profile = await me(fake, sqlite_db, settings)
    assert profile["username"] == "dave"
    assert profile["permissions"] == ["calculator.access"]

    stale = FakeAuthorize(claims={"uid": user_id, "sub": "dave", "token_version": 9})
    with pytest.raises(HTTPException) as exc:
        await me(stale, sqlite_db, settings)
    assert exc.value.status_code == 401


def test_expand_permissions_wildcard():
    from shared.security import ALL_PERMISSION_CODES, expand_permissions, hash_api_key

    assert expand_permissions(["*"]) == ALL_PERMISSION_CODES
    assert expand_permissions(["data.read", "unknown.code"]) == frozenset({"data.read"})
    assert hash_api_key("key", "secret") == hash_api_key("key", "secret")
    assert hash_api_key("key", "secret") != hash_api_key("other", "secret")
