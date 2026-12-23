from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from starlette.status import HTTP_401_UNAUTHORIZED, HTTP_403_FORBIDDEN

from fastapi_another_jwt_auth import AuthJWT
from shared.config import Settings, get_settings
from shared.database import Database, get_database
from shared.repositories.user import get_user_by_api_key_hash, get_user_by_id, get_user_by_login
from shared.security import (
    ALL_PERMISSION_CODES,
    AUTH_METHOD_API_KEY,
    AUTH_METHOD_PASSWORD,
    AuthenticatedPrincipal,
    hash_api_key,
    principal_from_user,
)


def _synthetic_principal() -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        user_id=None,
        login=None,
        role_id=None,
        role_slug="admin",
        role_name=None,
        permissions=ALL_PERMISSION_CODES,
        auth_method=AUTH_METHOD_PASSWORD,
    )


async def get_principal(
    request: Request,
    authorization: Annotated[AuthJWT, Depends()],
    db: Annotated[Database, Depends(get_database)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedPrincipal:
    if settings.DISABLE_ADMIN_AUTH_CHECK:
        return _synthetic_principal()

    api_key = request.headers.get("X-API-Key")
    async with db.session_context() as session:
        if api_key is not None:
            user = await get_user_by_api_key_hash(session, hash_api_key(api_key, settings.authjwt_secret_key))
            if user is None or not user.is_active or user.auth_method != AUTH_METHOD_API_KEY:
                raise HTTPException(status_code=HTTP_401_UNAUTHORIZED, detail="Invalid API key")
            return principal_from_user(user)

        authorization.jwt_required()
        claims: dict[str, Any] = authorization.get_raw_jwt() or {}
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
        return principal_from_user(user)


def require_permission(permission: str):
    async def _require(
        principal: Annotated[AuthenticatedPrincipal, Depends(get_principal)],
    ) -> AuthenticatedPrincipal:
        if permission not in principal.permissions:
            raise HTTPException(status_code=HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return principal

    return _require


def require_any_permission(*permissions: str):
    async def _require(
        principal: Annotated[AuthenticatedPrincipal, Depends(get_principal)],
    ) -> AuthenticatedPrincipal:
        if not any(permission in principal.permissions for permission in permissions):
            raise HTTPException(status_code=HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return principal

    return _require
