from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from starlette.status import (
    HTTP_404_NOT_FOUND,
    HTTP_409_CONFLICT,
    HTTP_422_UNPROCESSABLE_ENTITY,
)

from entrypoints.admin.dependencies.auth import require_any_permission, require_permission
from pydantic import BaseModel, Field
from shared.database import Database, get_database
from shared.orm.role import RoleModel
from shared.repositories.user import (
    count_users_by_role,
    get_role_by_id,
    get_role_by_slug,
    list_roles_with_user_counts,
)
from shared.security import ALL_PERMISSION_CODES, PERMISSION_CATALOG, AuthenticatedPrincipal

router = APIRouter(prefix="/roles", tags=["roles"])


class RoleCreatePayload(BaseModel):
    slug: str = Field(pattern=r"^[a-z][a-z0-9_-]*$", min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    permissions: list[str] = Field(default_factory=list)


class RolePatchPayload(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    permissions: list[str] | None = None


class RoleResponse(BaseModel):
    id: int  # noqa: A003
    slug: str
    name: str
    is_system: bool
    permissions: list[str]
    user_count: int


def _validate_permissions(permissions: list[str]) -> None:
    unknown = [code for code in permissions if code not in ALL_PERMISSION_CODES]
    if unknown:
        raise HTTPException(
            status_code=HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown permissions: {', '.join(sorted(set(unknown)))}",
        )


def _response(role: RoleModel, user_count: int) -> RoleResponse:
    return RoleResponse(
        id=role.id,
        slug=role.slug,
        name=role.name,
        is_system=role.is_system,
        permissions=list(role.permissions or []),
        user_count=user_count,
    )


@router.get("", response_model=list[RoleResponse])
async def get_roles(
    _: Annotated[
        AuthenticatedPrincipal,
        Depends(require_any_permission("users.read", "roles.read")),
    ],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        roles = await list_roles_with_user_counts(session)
        return [_response(role, count) for role, count in roles]


@router.get("/permissions")
async def get_permission_catalog(
    _: Annotated[AuthenticatedPrincipal, Depends(require_permission("roles.read"))],
):
    return list(PERMISSION_CATALOG)


@router.post("", response_model=RoleResponse, status_code=201)
async def create_role(
    payload: RoleCreatePayload,
    _: Annotated[AuthenticatedPrincipal, Depends(require_permission("roles.write"))],
    db: Annotated[Database, Depends(get_database)],
):
    _validate_permissions(payload.permissions)
    async with db.session_context() as session:
        if await get_role_by_slug(session, payload.slug) is not None:
            raise HTTPException(status_code=HTTP_409_CONFLICT, detail="Role slug already exists")
        role = RoleModel(
            slug=payload.slug,
            name=payload.name,
            is_system=False,
            permissions=list(payload.permissions),
        )
        session.add(role)
        await session.flush()
        return _response(role, 0)


@router.patch("/{role_id}", response_model=RoleResponse)
async def patch_role(
    role_id: int,
    payload: RolePatchPayload,
    _: Annotated[AuthenticatedPrincipal, Depends(require_permission("roles.write"))],
    db: Annotated[Database, Depends(get_database)],
):
    if payload.permissions is not None:
        _validate_permissions(payload.permissions)
    async with db.session_context() as session:
        role = await get_role_by_id(session, role_id)
        if role is None:
            raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="Role not found")
        if role.slug == "admin" and role.is_system:
            raise HTTPException(status_code=HTTP_409_CONFLICT, detail="System administrator role is immutable")
        if payload.name is not None:
            role.name = payload.name
        if payload.permissions is not None:
            role.permissions = list(payload.permissions)
        await session.flush()
        user_count = await count_users_by_role(session, role.id)
        return _response(role, user_count)


@router.delete("/{role_id}", status_code=204)
async def delete_role(
    role_id: int,
    _: Annotated[AuthenticatedPrincipal, Depends(require_permission("roles.write"))],
    db: Annotated[Database, Depends(get_database)],
):
    async with db.session_context() as session:
        role = await get_role_by_id(session, role_id)
        if role is None:
            raise HTTPException(status_code=HTTP_404_NOT_FOUND, detail="Role not found")
        if role.is_system:
            raise HTTPException(status_code=HTTP_409_CONFLICT, detail="System roles cannot be deleted")
        if await count_users_by_role(session, role.id) > 0:
            raise HTTPException(status_code=HTTP_409_CONFLICT, detail="Role is assigned to users")
        await session.delete(role)
        await session.flush()
    return None
