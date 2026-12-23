from fastapi import HTTPException

import bcrypt
import pytest


def _principal(user_id, slug="admin", permissions=None):
    from shared.security import ALL_PERMISSION_CODES, AuthenticatedPrincipal

    return AuthenticatedPrincipal(
        user_id=user_id,
        login=slug,
        role_id=1,
        role_slug=slug,
        role_name=slug,
        permissions=permissions if permissions is not None else ALL_PERMISSION_CODES,
        auth_method="password",
    )


async def _seed_admin(sqlite_db, login="root"):
    from shared.orm.user import UserModel
    from shared.repositories.user import ensure_system_roles, get_role_by_slug

    async with sqlite_db.session_context() as session:
        await ensure_system_roles(session)
        role = await get_role_by_slug(session, "admin")
        user = UserModel(
            login=login,
            password_hash=bcrypt.hashpw(b"root-password", bcrypt.gensalt()).decode("utf-8"),
            auth_method="password",
            role_id=role.id,
        )
        session.add(user)
        await session.flush()
        return user.id


async def _role_id(sqlite_db, slug):
    from shared.repositories.user import get_role_by_slug

    async with sqlite_db.session_context() as session:
        role = await get_role_by_slug(session, slug)
        return role.id


async def _user_by_key(session, api_key, settings):
    from shared.repositories.user import get_user_by_api_key_hash
    from shared.security import hash_api_key

    return await get_user_by_api_key_hash(session, hash_api_key(api_key, settings.authjwt_secret_key))


@pytest.mark.asyncio
async def test_create_password_and_api_users(sqlite_db):
    from entrypoints.admin.api.users import UserCreatePayload, create_user
    from shared.config import get_settings
    from shared.repositories.user import get_user_by_login

    settings = get_settings()
    admin_id = await _seed_admin(sqlite_db)
    actor = _principal(admin_id)
    user_role = await _role_id(sqlite_db, "user")

    created = await create_user(
        UserCreatePayload(login="alice", password="alice-password", role_id=user_role), actor, sqlite_db, settings
    )
    assert created.api_key is None
    async with sqlite_db.session_context() as session:
        alice = await get_user_by_login(session, "alice")
        assert bcrypt.checkpw(b"alice-password", alice.password_hash.encode("utf-8"))

    with pytest.raises(HTTPException) as exc:
        await create_user(
            UserCreatePayload(login="alice", password="other-password", role_id=user_role), actor, sqlite_db, settings
        )
    assert exc.value.status_code == 409

    with pytest.raises(HTTPException) as exc:
        await create_user(UserCreatePayload(login="nopass", role_id=user_role), actor, sqlite_db, settings)
    assert exc.value.status_code == 422

    created_api = await create_user(
        UserCreatePayload(login="svc", auth_method="api_key", role_id=user_role), actor, sqlite_db, settings
    )
    assert created_api.api_key
    assert created_api.api_key_hint == created_api.api_key[-4:]
    async with sqlite_db.session_context() as session:
        by_hash = await _user_by_key(session, created_api.api_key, settings)
        assert by_hash.login == "svc"
        assert by_hash.password_hash is None


@pytest.mark.asyncio
async def test_api_key_rotate_and_revoke(sqlite_db):
    from entrypoints.admin.api.users import (
        UserCreatePayload,
        create_user,
        revoke_api_key,
        rotate_api_key,
    )
    from shared.config import get_settings

    settings = get_settings()
    admin_id = await _seed_admin(sqlite_db)
    actor = _principal(admin_id)
    user_role = await _role_id(sqlite_db, "user")
    created = await create_user(
        UserCreatePayload(login="svc2", auth_method="api_key", role_id=user_role), actor, sqlite_db, settings
    )

    rotated = await rotate_api_key(created.id, actor, sqlite_db, settings)
    assert rotated.api_key != created.api_key
    async with sqlite_db.session_context() as session:
        assert await _user_by_key(session, created.api_key, settings) is None
        assert await _user_by_key(session, rotated.api_key, settings) is not None

    await revoke_api_key(created.id, actor, sqlite_db)
    async with sqlite_db.session_context() as session:
        assert await _user_by_key(session, rotated.api_key, settings) is None

    with pytest.raises(HTTPException) as exc:
        await revoke_api_key(created.id, actor, sqlite_db)
    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_patch_switches_auth_method_and_resets_password(sqlite_db):
    from entrypoints.admin.api.users import (
        UserCreatePayload,
        UserPatchPayload,
        create_user,
        patch_user,
    )
    from shared.config import get_settings
    from shared.repositories.user import get_user_by_id

    settings = get_settings()
    admin_id = await _seed_admin(sqlite_db)
    actor = _principal(admin_id)
    user_role = await _role_id(sqlite_db, "user")
    created = await create_user(
        UserCreatePayload(login="carol", password="carol-password", role_id=user_role), actor, sqlite_db, settings
    )

    switched = await patch_user(created.id, UserPatchPayload(auth_method="api_key"), actor, sqlite_db, settings)
    assert switched.api_key
    async with sqlite_db.session_context() as session:
        user = await get_user_by_id(session, created.id)
        assert user.password_hash is None
        assert user.token_version == 1

    with pytest.raises(HTTPException) as exc:
        await patch_user(created.id, UserPatchPayload(auth_method="password"), actor, sqlite_db, settings)
    assert exc.value.status_code == 422

    back = await patch_user(
        created.id,
        UserPatchPayload(auth_method="password", password="new-password"),
        actor,
        sqlite_db,
        settings,
    )
    assert back.auth_method == "password"
    assert back.api_key is None
    async with sqlite_db.session_context() as session:
        user = await get_user_by_id(session, created.id)
        assert user.api_key_hash is None
        assert bcrypt.checkpw(b"new-password", user.password_hash.encode("utf-8"))


@pytest.mark.asyncio
async def test_patch_guards_self_and_last_admin(sqlite_db):
    from entrypoints.admin.api.users import (
        UserCreatePayload,
        UserPatchPayload,
        create_user,
        patch_user,
    )
    from shared.config import get_settings

    settings = get_settings()
    admin_id = await _seed_admin(sqlite_db)
    actor = _principal(admin_id)
    admin_role = await _role_id(sqlite_db, "admin")
    user_role = await _role_id(sqlite_db, "user")

    with pytest.raises(HTTPException) as exc:
        await patch_user(admin_id, UserPatchPayload(is_active=False), actor, sqlite_db, settings)
    assert exc.value.status_code == 409

    with pytest.raises(HTTPException) as exc:
        await patch_user(admin_id, UserPatchPayload(role_id=user_role), actor, sqlite_db, settings)
    assert exc.value.status_code == 409

    second = await create_user(
        UserCreatePayload(login="admin2", password="admin2-password", role_id=admin_role), actor, sqlite_db, settings
    )
    demoted = await patch_user(second.id, UserPatchPayload(role_id=user_role), actor, sqlite_db, settings)
    assert demoted.role_slug == "user"

    with pytest.raises(HTTPException) as exc:
        await patch_user(admin_id, UserPatchPayload(role_id=user_role), actor, sqlite_db, settings)
    assert exc.value.status_code == 409


@pytest.mark.asyncio
async def test_roles_crud_and_guards(sqlite_db):
    from entrypoints.admin.api.roles import (
        RoleCreatePayload,
        RolePatchPayload,
        create_role,
        delete_role,
        patch_role,
    )
    from entrypoints.admin.api.users import UserCreatePayload, create_user
    from shared.config import get_settings

    settings = get_settings()
    admin_id = await _seed_admin(sqlite_db)
    actor = _principal(admin_id)

    role = await create_role(
        RoleCreatePayload(slug="analyst", name="Analyst", permissions=["data.read"]), actor, sqlite_db
    )
    assert role.user_count == 0
    assert role.is_system is False

    with pytest.raises(HTTPException) as exc:
        await create_role(RoleCreatePayload(slug="analyst", name="Copy"), actor, sqlite_db)
    assert exc.value.status_code == 409

    for bad_permissions in (["*"], ["unknown.code"]):
        with pytest.raises(HTTPException) as exc:
            await create_role(
                RoleCreatePayload(slug="badrole", name="Bad", permissions=bad_permissions), actor, sqlite_db
            )
        assert exc.value.status_code == 422

    manager_role_id = await _role_id(sqlite_db, "manager")
    patched = await patch_role(
        manager_role_id, RolePatchPayload(name="Team lead"), actor, sqlite_db
    )
    assert patched.name == "Team lead"

    admin_role_id = await _role_id(sqlite_db, "admin")
    with pytest.raises(HTTPException) as exc:
        await patch_role(admin_role_id, RolePatchPayload(name="Root"), actor, sqlite_db)
    assert exc.value.status_code == 409

    with pytest.raises(HTTPException) as exc:
        await delete_role(manager_role_id, actor, sqlite_db)
    assert exc.value.status_code == 409

    await create_user(
        UserCreatePayload(login="analyst1", password="analyst-password", role_id=role.id), actor, sqlite_db, settings
    )
    with pytest.raises(HTTPException) as exc:
        await delete_role(role.id, actor, sqlite_db)
    assert exc.value.status_code == 409

    empty = await create_role(RoleCreatePayload(slug="temp-role", name="Temp"), actor, sqlite_db)
    await delete_role(empty.id, actor, sqlite_db)
