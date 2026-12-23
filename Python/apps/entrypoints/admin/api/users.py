from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from starlette.status import (
    HTTP_404_NOT_FOUND,
    HTTP_409_CONFLICT,
    HTTP_422_UNPROCESSABLE_ENTITY,
)

import bcrypt
from entrypoints.admin.dependencies.auth import require_permission
from pydantic import BaseModel, Field
from shared.config import Settings, get_settings
from shared.database import Database, get_database
from shared.orm.user import UserModel
from shared.repositories.user import (
    count_active_admins,
    get_role_by_id,
    get_user_by_id,
    get_user_by_login,
    list_users,
)
from shared.security import (
    AUTH_METHOD_API_KEY,
    AUTH_METHOD_PASSWORD,
    AuthenticatedPrincipal,
    generate_api_key,
    hash_api_key,
)

router = APIRouter(prefix="/users", tags=["users"])


class UserCreatePayload(BaseModel):
    login: str = Field(min_length=1, max_length=128)
    auth_method: Literal["password", "api_key"] = "password"
    password: str | None = None
    role_id: int
    is_active: bool = True


class UserPatchPayload(BaseModel):
    auth_method: Literal["password", "api_key"] | None = None
    password: str | None = None
    role_id: int | None = None
    is_active: bool | None = None


class UserResponse(BaseModel):
    id: int  # noqa: A003
    login: str
    auth_method: str
    role_id: int
    role_slug: str | None
    role_name: str | None
    is_active: bool
    api_key_hint: str | None
    api_key_created_at: datetime | None


class UserCreateResponse(UserResponse):
    api_key: str | None = None


class ApiKeyResponse(BaseModel):
    api_key: str
    api_key_hint: str
    api_key_created_at: datetime


def _hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _response(user: UserModel, api_key: str | None = None) -> UserCreateResponse:
    return UserCreateResponse(
        id=user.id,
        login=user.login,
        auth_method=user.auth_method,
        role_id=user.role_id,
        role_slug=user.role.slug if user.role else None,
        role_name=user.role.name if user.role else None,
        is_active=user.is_active,
        api_key_hint=user.api_key_hint,
        api_key_created_at=user.api_key_created_at,
        api_key=api_key,
    )


def _assign_api_key(user: UserModel, secret: str) -> str:
    api_key, hint = generate_api_key()
    user.api_key_hash = hash_api_key(api_key, secret)
    user.api_key_hint = hint
    user.api_key_created_at = datetime.now(UTC).replace(tzinfo=None)
    return api_key


def _clear_api_key(user: UserModel) -> None:
    user.api_key_hash = None
    user.api_key_hint = None
    user.api_key_created_at = None


async def _get_user_or_404(session, user_id: int) -> UserModel:
    user = await get_user_by_id(session, user_id)
    if user is None:
        raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.get("", response_model=list[UserResponse])
async def get_users(
    _: Annotated[AuthenticatedPrincipal, Depends(require_permission("users.read"))],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        users = await list_users(session)
        return [_response(user) for user in users]


@router.post("", response_model=UserCreateResponse, status_code=201)
async def create_user(
    payload: UserCreatePayload,
    _: Annotated[AuthenticatedPrincipal, Depends(require_permission("users.write"))],
    db: Annotated[Database, Depends(get_database)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    if payload.auth_method == AUTH_METHOD_PASSWORD and not payload.password:
        raise HTTPException(status_code=HTTP_422_UNPROCESSABLE_ENTITY, detail="Password is required")
    if payload.auth_method == AUTH_METHOD_API_KEY and payload.password is not None:
        raise HTTPException(
            status_code=HTTP_422_UNPROCESSABLE_ENTITY, detail="Password must not be set for API-key users"
        )

    async with db.session_context() as session:
        role = await get_role_by_id(session, payload.role_id)
        if role is None:
            raise HTTPException(status_code=HTTP_422_UNPROCESSABLE_ENTITY, detail="Role not found")
        if await get_user_by_login(session, payload.login) is not None:
            raise HTTPException(status_code=HTTP_409_CONFLICT, detail="Login already exists")

        user = UserModel(
            login=payload.login,
            password_hash=_hash_password(payload.password) if payload.password else None,
            auth_method=payload.auth_method,
            role_id=role.id,
            is_active=payload.is_active,
        )
        session.add(user)
        await session.flush()

        generated_key = (
            _assign_api_key(user, settings.authjwt_secret_key) if payload.auth_method == AUTH_METHOD_API_KEY else None
        )
        user.role = role
        await session.flush()
        return _response(user, generated_key)


def _ensure_self_guards(user: UserModel, principal: AuthenticatedPrincipal, payload: UserPatchPayload) -> None:
    if principal.user_id != user.id:
        return
    if payload.is_active is False:
        raise HTTPException(status_code=HTTP_409_CONFLICT, detail="You cannot deactivate yourself")
    if payload.auth_method is not None and payload.auth_method != user.auth_method:
        raise HTTPException(status_code=HTTP_409_CONFLICT, detail="You cannot change your own auth method")


async def _ensure_admin_remains(session, user: UserModel, effective_role_slug, effective_active) -> None:
    is_admin = user.is_active and user.role is not None and user.role.slug == "admin"
    still_admin = bool(effective_active) and effective_role_slug == "admin"
    if is_admin and not still_admin and await count_active_admins(session) <= 1:
        raise HTTPException(status_code=HTTP_409_CONFLICT, detail="At least one active administrator is required")


def _apply_credential_change(
    user: UserModel, payload: UserPatchPayload, requested_method: str, secret: str
) -> str | None:
    if payload.password is not None and requested_method != AUTH_METHOD_PASSWORD:
        raise HTTPException(
            status_code=HTTP_422_UNPROCESSABLE_ENTITY, detail="Password can only be set for password users"
        )
    generated_key = None
    if requested_method != user.auth_method:
        if requested_method == AUTH_METHOD_API_KEY:
            generated_key = _assign_api_key(user, secret)
            user.password_hash = None
        else:
            if not payload.password:
                raise HTTPException(status_code=HTTP_422_UNPROCESSABLE_ENTITY, detail="Password is required")
            user.password_hash = _hash_password(payload.password)
            _clear_api_key(user)
        user.auth_method = requested_method
        user.token_version += 1
    elif payload.password is not None:
        user.password_hash = _hash_password(payload.password)
        user.token_version += 1
    return generated_key


@router.patch("/{user_id}", response_model=UserCreateResponse)
async def patch_user(
    user_id: int,
    payload: UserPatchPayload,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_permission("users.write"))],
    db: Annotated[Database, Depends(get_database)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    async with db.session_context() as session:
        user = await _get_user_or_404(session, user_id)
        _ensure_self_guards(user, principal, payload)

        new_role = await get_role_by_id(session, payload.role_id) if payload.role_id is not None else None
        if payload.role_id is not None and new_role is None:
            raise HTTPException(status_code=HTTP_422_UNPROCESSABLE_ENTITY, detail="Role not found")

        effective_role_slug = new_role.slug if new_role is not None else (user.role.slug if user.role else None)
        effective_active = payload.is_active if payload.is_active is not None else user.is_active
        await _ensure_admin_remains(session, user, effective_role_slug, effective_active)

        requested_method = payload.auth_method or user.auth_method
        generated_key = _apply_credential_change(user, payload, requested_method, settings.authjwt_secret_key)

        if new_role is not None:
            user.role_id = new_role.id
            user.role = new_role
        if payload.is_active is not None:
            user.is_active = payload.is_active

        await session.flush()
        return _response(user, generated_key)


@router.post("/{user_id}/api-key/rotate", response_model=ApiKeyResponse)
async def rotate_api_key(
    user_id: int,
    _: Annotated[AuthenticatedPrincipal, Depends(require_permission("users.write"))],
    db: Annotated[Database, Depends(get_database)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    async with db.session_context() as session:
        user = await _get_user_or_404(session, user_id)
        if user.auth_method != AUTH_METHOD_API_KEY:
            raise HTTPException(status_code=HTTP_409_CONFLICT, detail="User does not use API-key authentication")
        api_key = _assign_api_key(user, settings.authjwt_secret_key)
        await session.flush()
        return ApiKeyResponse(
            api_key=api_key,
            api_key_hint=user.api_key_hint,
            api_key_created_at=user.api_key_created_at,
        )


@router.delete("/{user_id}/api-key", status_code=204)
async def revoke_api_key(
    user_id: int,
    _: Annotated[AuthenticatedPrincipal, Depends(require_permission("users.write"))],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        user = await _get_user_or_404(session, user_id)
        if user.auth_method != AUTH_METHOD_API_KEY or not user.api_key_hash:
            raise HTTPException(status_code=HTTP_409_CONFLICT, detail="User has no API key to revoke")
        _clear_api_key(user)
        await session.flush()
    return None
