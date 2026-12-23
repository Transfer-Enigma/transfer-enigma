import enum
import hashlib
import json
import logging
from collections.abc import Awaitable, Callable, Mapping, Set
from inspect import Parameter, Signature, signature
from types import GenericAlias
from typing import Annotated, cast

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query

from entrypoints.admin.dependencies.auth import request_auth
from pydantic import BaseModel
from services.cache.backend import CacheBackend
from services.cache.registry import get_cache_registry
from services.crud.base import CRUDBase, CrudOperation, FilterValue, WriteEvent
from services.crud.exceptions import (
    CrudConflictError,
    CrudForbiddenError,
    CrudNotFoundError,
    CrudValidationError,
)
from shared.database import Base, Database, get_database
from shared.models.cache import CacheEntity
from sqlalchemy.ext.asyncio import AsyncSession

ALL_OPERATIONS: frozenset[CrudOperation] = frozenset(
    {"list", "get", "create", "update", "patch", "delete"}
)

logger = logging.getLogger(__name__)

AuthDep = Annotated[None, Depends(request_auth)]
DbDep = Annotated[Database, Depends(get_database)]

_RESERVED_FILTER_PARAMS = frozenset({"db", "_", "background_tasks", "payload", "entity_id"})

_ERROR_STATUS: dict[type[Exception], int] = {
    CrudNotFoundError: 404,
    CrudConflictError: 409,
    CrudForbiddenError: 403,
    CrudValidationError: 400,
}


type WriteHook[ModelT: Base] = Callable[[WriteEvent[ModelT], BackgroundTasks], Awaitable[None]]


def http_error(exc: Exception) -> HTTPException:
    """Map a domain CRUD error to HTTP (subclasses keep their parent status)."""
    status = 500
    for klass in type(exc).__mro__:
        if klass in _ERROR_STATUS:
            status = _ERROR_STATUS[klass]
            break
    detail = getattr(exc, "detail", str(exc))
    return HTTPException(status_code=status, detail=detail)


def register_crud_routes[  # noqa: C901
    ModelT: Base,
    CreateT: BaseModel,
    PatchT: BaseModel,
    ResponseT: BaseModel,
](
    router: APIRouter,
    *,
    name: str,
    path: str,
    service: CRUDBase[ModelT, CreateT, PatchT],
    response_schema: type[ResponseT],
    list_response_schema: type[BaseModel] | None = None,
    operations: Set[CrudOperation] = ALL_OPERATIONS,
    on_write: WriteHook[ModelT] | None = None,
    cache_responses: bool = True,
) -> None:
    """Register the standard CRUD routes for one resource on ``router``.

    The service layer works with ORM instances and DTOs; this factory owns
    the HTTP shell: auth/session dependencies, payload/response conversion,
    domain-error mapping and the optional ``on_write`` hook. Item routes use
    a generic ``{entity_id}`` path parameter. With ``cache_responses`` the
    factory caches response DTOs under the ``crud`` cache policy and
    invalidates the resource prefix after every committed write.
    """
    unknown_operations = set(operations) - ALL_OPERATIONS
    if unknown_operations:
        raise TypeError(f"Unknown CRUD operations for {name!r}: {sorted(unknown_operations)}")
    _validate_registration(service, response_schema, list_response_schema or response_schema)
    list_schema = list_response_schema or response_schema
    list_response_model = cast(type[list[BaseModel]], GenericAlias(list, list_schema))
    item_path = f"{path}/{{entity_id}}" if path else "/{entity_id}"

    def _response_backend() -> CacheBackend:
        return get_cache_registry().backend(CacheEntity.CRUD)

    def _list_cache_parts(filters: Mapping[str, FilterValue]) -> tuple[str, str, str]:
        canonical = {
            key: (value.value if isinstance(value, enum.Enum) else value)
            for key, value in sorted(filters.items())
            if value is not None and value != ""
        }
        digest = hashlib.sha256(
            json.dumps(canonical, sort_keys=True, default=str).encode()
        ).hexdigest()
        return (name, "__list__", digest)

    def _snapshot(instance: ModelT | None) -> ModelT | None:
        if instance is None:
            return None
        values = {
            column.key: getattr(instance, column.key)
            for column in service.model.__table__.columns  # type: ignore[attr-defined]
        }
        return cast(ModelT, type(instance)(**values))

    def _param(param_name: str, annotation: object, default: object = Parameter.empty) -> Parameter:
        return Parameter(
            param_name,
            Parameter.POSITIONAL_OR_KEYWORD,
            annotation=annotation,
            default=default,
        )

    def _deps() -> list[Parameter]:
        return [
            _param("background_tasks", BackgroundTasks),
            _param("_", AuthDep),
            _param("db", DbDep),
        ]

    def _finish(
        endpoint: Callable[..., Awaitable[object]],
        annotations: Mapping[str, object],
    ) -> Callable[..., Awaitable[object]]:
        endpoint.__annotations__ = {**endpoint.__annotations__, **annotations}
        current = signature(endpoint)
        params = [
            param.replace(annotation=annotations[param.name])
            if param.name in annotations
            else param
            for param in current.parameters.values()
        ]
        endpoint.__signature__ = current.replace(  # type: ignore[attr-defined]
            parameters=params,
            return_annotation=annotations.get("return", current.return_annotation),
        )
        endpoint.__name__ = f"{name}_{endpoint.__name__.removesuffix('_endpoint')}"
        return endpoint

    async def _run_write(
        operation: CrudOperation,
        db: Database,
        background_tasks: BackgroundTasks,
        work: Callable[[AsyncSession], Awaitable[object]],
        *,
        entity_id: int | None = None,
    ) -> ResponseT | None:
        if cache_responses and operation == "get":
            cached = await _response_backend().get(
                name, str(entity_id), model=response_schema, many=False
            )
            if cached is not None:
                return cast(ResponseT, cached)
        try:
            async with db.session_context() as session:
                old_snapshot: ModelT | None = None
                if on_write is not None and operation in {"update", "patch", "delete"}:
                    old_snapshot = _snapshot(await service.get(session, cast(int, entity_id)))
                result = await work(session)
                new_snapshot = (
                    _snapshot(cast("ModelT | None", result))
                    if on_write is not None and operation not in {"list", "get"}
                    else None
                )
                converted = (
                    None if operation == "delete" else response_schema.model_validate(result)
                )
            # The session context committed on exit; hooks run post-commit.
            # A hook failure must not discard the committed response.
            if on_write is not None and operation not in {"list", "get"}:
                try:
                    await on_write(
                        WriteEvent(operation, old_snapshot, new_snapshot),
                        background_tasks,
                    )
                except Exception:
                    logger.exception(
                        "on_write hook failed after commit for %s %s", operation, name
                    )
            if cache_responses and operation in {"create", "update", "patch", "delete"}:
                backend = _response_backend()
                await backend.delete_prefix(name)
                if operation != "delete" and converted is not None:
                    await backend.set(
                        name,
                        str(cast(int, converted.id)),  # type: ignore[attr-defined]
                        data=converted,
                        dump=True,
                    )
            return converted
        except (CrudNotFoundError, CrudConflictError, CrudForbiddenError, CrudValidationError) as exc:
            raise http_error(exc) from exc

    if "list" in operations:

        async def list_endpoint(**kwargs: object) -> object:
            db = cast(Database, kwargs.pop("db"))
            kwargs.pop("background_tasks")
            kwargs.pop("_")
            filters = cast(dict[str, FilterValue], kwargs)
            parts = _list_cache_parts(filters) if cache_responses else None
            try:
                if parts is not None:
                    cached = await _response_backend().get(
                        *parts, model=list_schema, many=True
                    )
                    if cached is not None:
                        return cached
                async with db.session_context() as session:
                    items = await service.list(session, filters)
                    result = [list_schema.model_validate(item) for item in items]
                if parts is not None:
                    await _response_backend().set(*parts, data=result, dump=True)
                return result
            except (CrudNotFoundError, CrudConflictError, CrudForbiddenError, CrudValidationError) as exc:
                raise http_error(exc) from exc

        params = _deps()
        for fd in service.list_filters:
            params.append(
                _param(
                    fd.param,
                    fd.py_type | None,
                    Query(default=None, description=fd.description or None),
                )
            )
        list_endpoint.__signature__ = Signature(  # type: ignore[attr-defined]
            params, return_annotation=list_response_model
        )
        router.add_api_route(
            path,
            _finish(list_endpoint, {}),
            methods=["GET"],
            response_model=list_response_model,
            operation_id=f"list_{name}",
        )

    if "get" in operations:

        async def get_endpoint(
            entity_id: int,
            background_tasks: BackgroundTasks,
            _: AuthDep,
            db: DbDep,
        ) -> ResponseT:
            result = await _run_write(
                "get",
                db,
                background_tasks,
                lambda session: service.get(session, entity_id),
                entity_id=entity_id,
            )
            return cast(ResponseT, result)

        router.add_api_route(
            item_path,
            _finish(get_endpoint, {"return": response_schema}),
            methods=["GET"],
            response_model=response_schema,
            operation_id=f"get_{name}",
        )

    if "create" in operations:

        async def create_endpoint(
            payload: CreateT,
            background_tasks: BackgroundTasks,
            _: AuthDep,
            db: DbDep,
        ) -> ResponseT:
            result = await _run_write(
                "create",
                db,
                background_tasks,
                lambda session: service.create(session, payload),
            )
            return cast(ResponseT, result)

        router.add_api_route(
            path,
            _finish(
                create_endpoint,
                {"payload": service.create_schema, "return": response_schema},
            ),
            methods=["POST"],
            response_model=response_schema,
            status_code=201,
            operation_id=f"create_{name}",
        )

    if "update" in operations:

        async def update_endpoint(
            entity_id: int,
            payload: CreateT,
            background_tasks: BackgroundTasks,
            _: AuthDep,
            db: DbDep,
        ) -> ResponseT:
            result = await _run_write(
                "update",
                db,
                background_tasks,
                lambda session: service.update(session, entity_id, payload),
                entity_id=entity_id,
            )
            return cast(ResponseT, result)

        router.add_api_route(
            item_path,
            _finish(
                update_endpoint,
                {"payload": service.create_schema, "return": response_schema},
            ),
            methods=["PUT"],
            response_model=response_schema,
            operation_id=f"update_{name}",
        )

    if "patch" in operations:

        async def patch_endpoint(
            entity_id: int,
            payload: PatchT,
            background_tasks: BackgroundTasks,
            _: AuthDep,
            db: DbDep,
        ) -> ResponseT:
            result = await _run_write(
                "patch",
                db,
                background_tasks,
                lambda session: service.patch(session, entity_id, payload),
                entity_id=entity_id,
            )
            return cast(ResponseT, result)

        router.add_api_route(
            item_path,
            _finish(
                patch_endpoint,
                {"payload": service.patch_schema, "return": response_schema},
            ),
            methods=["PATCH"],
            response_model=response_schema,
            operation_id=f"patch_{name}",
        )

    if "delete" in operations:

        async def delete_endpoint(
            entity_id: int,
            background_tasks: BackgroundTasks,
            _: AuthDep,
            db: DbDep,
        ) -> None:
            await _run_write(
                "delete",
                db,
                background_tasks,
                lambda session: service.delete(session, entity_id),
                entity_id=entity_id,
            )

        router.add_api_route(
            item_path,
            _finish(delete_endpoint, {}),
            methods=["DELETE"],
            status_code=204,
            operation_id=f"delete_{name}",
        )


def _validate_registration[  # noqa: C901
    ModelT: Base,
    CreateT: BaseModel,
    PatchT: BaseModel,
](
    service: CRUDBase[ModelT, CreateT, PatchT],
    response_schema: type[BaseModel],
    list_response_schema: type[BaseModel],
) -> None:
    """Fail fast at import time when a resource configuration is inconsistent."""
    model = service.model
    mapper_attrs = set(model.__mapper__.attrs.keys())
    columns = set(model.__table__.columns.keys())  # type: ignore[attr-defined]

    for label, schema in (
        ("response", response_schema),
        ("list_response", list_response_schema),
    ):
        if schema.model_config.get("from_attributes") is not True:
            raise TypeError(
                f"{model.__name__} {label} schema {schema.__name__} must set "
                "model_config from_attributes=True"
            )
        unknown = set(schema.model_fields) - mapper_attrs
        if unknown:
            raise TypeError(
                f"{model.__name__} {label} schema {schema.__name__} has fields "
                f"not present on the model: {sorted(unknown)}"
            )

    for label, schema in (("create", service.create_schema), ("patch", service.patch_schema)):
        unknown = set(schema.model_fields) - columns - set(service.non_column_fields)
        if unknown:
            raise TypeError(
                f"{model.__name__} {label} schema {schema.__name__} has fields "
                f"not present on the model: {sorted(unknown)}"
            )

    seen_params: set[str] = set()
    for fd in service.list_filters:
        if fd.param in _RESERVED_FILTER_PARAMS or fd.param in seen_params:
            raise TypeError(
                f"{model.__name__} filter param {fd.param!r} is reserved or duplicated"
            )
        seen_params.add(fd.param)
        for column in fd.columns:
            if column.key not in columns:
                raise TypeError(
                    f"{model.__name__} filter {fd.param!r} column {column.key!r} "
                    "does not belong to the model"
                )

    unknown_unique = set(service.unique_fields) - columns
    if unknown_unique:
        raise TypeError(
            f"{model.__name__} unique_fields not present on the model: {sorted(unknown_unique)}"
        )
