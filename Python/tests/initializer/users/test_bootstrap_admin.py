from types import SimpleNamespace
from unittest.mock import patch

import bcrypt


def _settings(login=None, password=None):
    return SimpleNamespace(admin_login=login, admin_password=password)


def _patch_seed(sqlite_db, settings):
    return (
        patch("services.users.seed.get_database", return_value=sqlite_db),
        patch("services.users.seed.get_settings", return_value=settings),
    )


async def test_creates_bootstrap_admin_once(sqlite_db):
    from services.users.seed import ensure_bootstrap_admin
    from shared.repositories.user import get_user_by_login

    db_patch, settings_patch = _patch_seed(sqlite_db, _settings("root", "root-password"))
    with db_patch, settings_patch:
        await ensure_bootstrap_admin()
        async with sqlite_db.session_context() as session:
            admin = await get_user_by_login(session, "root")
            assert admin is not None
            assert admin.role.slug == "admin"
            assert bcrypt.checkpw(b"root-password", admin.password_hash.encode("utf-8"))
            admin.password_hash = bcrypt.hashpw(b"changed-password", bcrypt.gensalt()).decode("utf-8")

        await ensure_bootstrap_admin()

    async with sqlite_db.session_context() as session:
        admin = await get_user_by_login(session, "root")
        assert bcrypt.checkpw(b"changed-password", admin.password_hash.encode("utf-8"))


async def test_skips_bootstrap_admin_when_env_missing(sqlite_db):
    from services.users.seed import ensure_bootstrap_admin
    from shared.repositories.user import get_role_by_slug, get_user_by_login

    for login, password in [(None, None), ("root", None), (None, "root-password"), ("", "")]:
        db_patch, settings_patch = _patch_seed(sqlite_db, _settings(login, password))
        with db_patch, settings_patch:
            await ensure_bootstrap_admin()

    async with sqlite_db.session_context() as session:
        assert await get_user_by_login(session, "root") is None
        assert await get_role_by_slug(session, "admin") is not None
