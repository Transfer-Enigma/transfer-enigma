from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status

from data.cache.storage import RedisStorage
from entrypoints.admin.api.crud_factory import http_error, register_crud_routes
from entrypoints.admin.dependencies.auth import request_auth
from entrypoints.admin.schemas.data_browser import (
    CacheEntriesResponse,
    CacheEntryItem,
    CacheInvalidateResponse,
    CachePolicyResponse,
)
from services.cache.backend import cache_prefix, flush_cache
from services.cache.registry import get_cache_registry
from services.crud.base import WriteEvent
from services.crud.cache_policies import crud_cache_policies
from services.crud.exceptions import CrudNotFoundError
from shared.database import Database, get_database
from shared.models.cache import CacheEntity
from shared.orm.cache_policy import CachePolicyModel

router = APIRouter(prefix="/cache/policies", tags=["cache-policies"])


async def _reload_registry(
    event: WriteEvent[CachePolicyModel], background_tasks: BackgroundTasks
) -> None:
    await get_cache_registry().load()


register_crud_routes(
    router,
    name="cache_policies",
    path="",
    service=crud_cache_policies,
    response_schema=CachePolicyResponse,
    operations={"list", "get", "patch"},
    on_write=_reload_registry,
)


@router.get("/{policy_id}/entries", response_model=CacheEntriesResponse)
async def list_cache_policy_entries(
    policy_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
):
    """Show what a policy has stored right now, up to ``limit`` values."""
    try:
        async with db.session_context() as session:
            policy = await crud_cache_policies.get(session, policy_id)
    except CrudNotFoundError as exc:
        raise http_error(exc) from exc

    try:
        entity = CacheEntity(policy.entity)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown cache entity {policy.entity!r}",
        ) from exc

    backend = get_cache_registry().backend(entity, source=policy.source)
    entries = await backend.entries(limit=limit)
    return CacheEntriesResponse(
        policy_id=policy_id,
        prefix=cache_prefix(entity, policy.source),
        count=len(entries),
        entries=[CacheEntryItem(key=key, value=value) for key, value in entries],
    )


@router.post("/invalidate", response_model=CacheInvalidateResponse)
async def invalidate_all_cache(
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    """Remove every cached value of every configured policy."""
    async with db.session_context() as session:
        policies = await crud_cache_policies.list(session, {})

    storage = RedisStorage()
    deleted = 0
    for policy in policies:
        deleted += await flush_cache(storage, CacheEntity(policy.entity), policy.source)
    return CacheInvalidateResponse(deleted=deleted)


@router.post("/{policy_id}/invalidate", response_model=CacheInvalidateResponse)
async def invalidate_cache_policy(
    policy_id: int,
    _: Annotated[None, Depends(request_auth)],
    db: Annotated[Database, Depends(get_database)],
):
    """Remove every cached value of a single policy."""
    try:
        async with db.session_context() as session:
            policy = await crud_cache_policies.get(session, policy_id)
    except CrudNotFoundError as exc:
        raise http_error(exc) from exc

    deleted = await flush_cache(RedisStorage(), CacheEntity(policy.entity), policy.source)
    return CacheInvalidateResponse(deleted=deleted)
