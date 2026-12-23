from typing import Annotated

from fastapi import Depends, HTTPException, Request
from starlette.status import HTTP_401_UNAUTHORIZED, HTTP_403_FORBIDDEN

from fastapi_another_jwt_auth import AuthJWT
from pydantic import BaseModel, Field
from shared.config import Settings, get_settings
from shared.database import Database, get_database
from shared.repositories.demo_guest import get_demo_guest_by_uid
from shared.repositories.user import get_user_by_api_key_hash, get_user_by_id, get_user_by_login
from shared.security import (
    AUTH_METHOD_API_KEY,
    AUTH_METHOD_PASSWORD,
    AuthenticatedPrincipal,
    hash_api_key,
    principal_from_user,
)

from .auth import request_auth


class AuthContext(BaseModel):
    is_demo: bool = False
    sea_profit: float = 0.0
    sea_profit_currency: str = "USD"
    rail_profit: float = 0.0
    rail_profit_currency: str = "USD"
    demo_uid: str | None = None
    user_id: int | None = None
    username: str | None = None
    role_slug: str | None = None
    role_name: str | None = None
    permissions: list[str] = Field(default_factory=list)
    auth_method: str | None = None


def _context_from_principal(principal: AuthenticatedPrincipal) -> AuthContext:
    return AuthContext(
        user_id=principal.user_id,
        username=principal.login,
        role_slug=principal.role_slug,
        role_name=principal.role_name,
        permissions=sorted(principal.permissions),
        auth_method=principal.auth_method,
    )


async def _context_from_api_key(db: Database, settings: Settings, api_key: str) -> AuthContext:
    async with db.session_context() as session:
        user = await get_user_by_api_key_hash(session, hash_api_key(api_key, settings.authjwt_secret_key))
        if user is None or not user.is_active or user.auth_method != AUTH_METHOD_API_KEY:
            raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail="Invalid API key")
        context = _context_from_principal(principal_from_user(user))
    if "calculator.access" not in context.permissions:
        raise HTTPException(status_code=HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    return context


async def _context_from_jwt(
    authorization: AuthJWT,
    db: Database,
    settings: Settings,
) -> AuthContext:
    request_auth(authorization, settings)
    if settings.DISABLE_USER_AUTH_CHECK:
        return AuthContext()

    async with db.session_context() as session:
        claims = authorization.get_raw_jwt() or {}
        uid = claims.get("uid")
        user = await get_user_by_id(session, int(uid)) if uid is not None else None
        if user is None:
            subject = authorization.get_jwt_subject()
            user = await get_user_by_login(session, str(subject)) if subject is not None else None
        if (
            user is None
            or not user.is_active
            or user.auth_method != AUTH_METHOD_PASSWORD
            or claims.get("token_version") != user.token_version
        ):
            raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail="Incorrect login or password")
        context = _context_from_principal(principal_from_user(user))
    if "calculator.access" not in context.permissions:
        raise HTTPException(status_code=HTTP_403_FORBIDDEN, detail="Insufficient permissions")
    return context


async def get_auth_context(
    request: Request,
    authorization: Annotated[AuthJWT, Depends()],
    db: Annotated[Database, Depends(get_database)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthContext:
    demo_uid = request.headers.get("X-Demo-User-UID")
    if demo_uid:
        async with db.session_context() as session:
            guest = await get_demo_guest_by_uid(session, demo_uid)

        if guest:
            return AuthContext(
                is_demo=True,
                demo_uid=demo_uid,
                sea_profit=float(guest.sea_profit),
                sea_profit_currency=guest.sea_profit_currency,
                rail_profit=float(guest.rail_profit),
                rail_profit_currency=guest.rail_profit_currency,
                auth_method="demo",
            )

    api_key = request.headers.get("X-API-Key")
    if api_key is not None:
        return await _context_from_api_key(db, settings, api_key)

    return await _context_from_jwt(authorization, db, settings)
