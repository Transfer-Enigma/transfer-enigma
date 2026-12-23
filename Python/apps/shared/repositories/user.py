from shared.orm.role import RoleModel
from shared.orm.user import UserModel
from shared.security import SYSTEM_ROLE_DEFAULTS
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload


def _user_with_role():
    return select(UserModel).options(selectinload(UserModel.role))


async def get_user_by_login(session: AsyncSession, login: str) -> UserModel | None:
    result = await session.execute(_user_with_role().where(UserModel.login == login))
    return result.scalar_one_or_none()


async def get_user_by_id(session: AsyncSession, user_id: int) -> UserModel | None:
    result = await session.execute(_user_with_role().where(UserModel.id == user_id))
    return result.scalar_one_or_none()


async def get_user_by_api_key_hash(session: AsyncSession, api_key_hash: str) -> UserModel | None:
    result = await session.execute(_user_with_role().where(UserModel.api_key_hash == api_key_hash))
    return result.scalar_one_or_none()


async def get_role_by_slug(session: AsyncSession, slug: str) -> RoleModel | None:
    result = await session.execute(select(RoleModel).where(RoleModel.slug == slug))
    return result.scalar_one_or_none()


async def get_role_by_id(session: AsyncSession, role_id: int) -> RoleModel | None:
    return await session.get(RoleModel, role_id)


async def ensure_system_roles(session: AsyncSession) -> None:
    for defaults in SYSTEM_ROLE_DEFAULTS:
        if await get_role_by_slug(session, defaults["slug"]) is None:
            session.add(
                RoleModel(
                    slug=defaults["slug"],
                    name=defaults["name"],
                    is_system=True,
                    permissions=list(defaults["permissions"]),
                )
            )
    await session.flush()
