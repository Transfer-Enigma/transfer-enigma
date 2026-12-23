"""Bootstrap admin seed service.

Creates the env-configured admin account if it does not exist yet.
"""

import logging

import bcrypt
from shared.config import get_settings
from shared.database import get_database
from shared.orm.user import UserModel
from shared.repositories.user import ensure_system_roles, get_role_by_slug, get_user_by_login
from shared.security import AUTH_METHOD_PASSWORD

logger = logging.getLogger(__name__)


async def do_seed() -> None:
    """Create missing system roles and the bootstrap admin account."""
    await ensure_bootstrap_admin()


async def ensure_bootstrap_admin() -> None:
    settings = get_settings()
    async with get_database().session_context() as session:
        await ensure_system_roles(session)
        if not settings.admin_login or not settings.admin_password:
            logger.info("Bootstrap admin skipped: ADMIN_LOGIN/ADMIN_PASSWORD are not both set")
            return
        if await get_user_by_login(session, settings.admin_login) is not None:
            return
        admin_role = await get_role_by_slug(session, "admin")
        assert admin_role is not None
        password_hash = bcrypt.hashpw(settings.admin_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
        session.add(
            UserModel(
                login=settings.admin_login,
                password_hash=password_hash,
                auth_method=AUTH_METHOD_PASSWORD,
                role_id=admin_role.id,
            )
        )
        logger.info("Created bootstrap admin user: %s", settings.admin_login)
