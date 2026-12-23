import enum
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any, ClassVar, Literal

from pydantic import BaseModel
from services.crud.exceptions import (
    CrudConflictError,
    CrudNotFoundError,
    CrudValidationError,
)
from shared.database import Base
from sqlalchemy import Select, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.sql.elements import ColumnElement

FilterOperator = Literal["eq", "like", "gte", "lte"]
FilterValue = str | int | float | bool | enum.Enum
CrudOperation = Literal["list", "get", "create", "update", "patch", "delete"]


@dataclass(frozen=True)
class FilterDef:
    """One list filter: query param -> column(s), typed for the router layer.

    ``columns`` holds SQLAlchemy instrumented attributes; several columns
    mean an OR group. ``py_type`` is the query-param type the entrypoint
    factory exposes (``str``/``int``/``float`` or an Enum class).
    """

    param: str
    # Any is SQLAlchemy's own typing for instrumented attributes.
    columns: tuple[InstrumentedAttribute[Any], ...]
    operator: FilterOperator = "eq"
    py_type: type[str] | type[int] | type[float] | type[bool] | type[enum.Enum] = str
    description: str = ""
    converter: Callable[[FilterValue], FilterValue] | None = None


@dataclass(frozen=True)
class WriteEvent[ModelT: Base]:
    """Column snapshot of a write, handed to ``on_write`` hooks in-session."""

    action: CrudOperation
    old: ModelT | None
    new: ModelT | None


class CRUDBase[ModelT: Base, CreateT: BaseModel, PatchT: BaseModel]:
    """Generic CRUD over an ORM model with typed create/patch DTOs.

    Subclasses declare the model, DTOs and filters, and override the hooks
    only for entity-specific rules. All methods return ORM instances; the
    entrypoint layer owns HTTP concerns and response conversion.
    """

    model: ClassVar[type[ModelT]]
    create_schema: ClassVar[type[CreateT]]
    patch_schema: ClassVar[type[PatchT]]
    list_filters: ClassVar[tuple[FilterDef, ...]] = ()
    unique_fields: ClassVar[tuple[str, ...]] = ()
    unique_detail: ClassVar[str] = ""
    not_found_name: ClassVar[str] = ""
    load_options: ClassVar[tuple[Any, ...]] = ()
    non_column_fields: ClassVar[frozenset[str]] = frozenset()
    # Fields PATCH may clear by sending "": dumps as None instead of skipping.
    patch_nullable_fields: ClassVar[frozenset[str]] = frozenset()

    async def list(self, session: AsyncSession, filters: Mapping[str, FilterValue]) -> list[ModelT]:  # noqa: A003
        stmt = select(self.model)
        stmt = self._apply_list_filters(stmt, filters)
        id_column = self.model.id  # type: ignore[attr-defined]
        result = await session.execute(stmt.order_by(id_column))
        return list(result.scalars())

    async def get(self, session: AsyncSession, id: int) -> ModelT:  # noqa: A002
        return await self._load_or_404(session, id)

    async def create(self, session: AsyncSession, data: CreateT) -> ModelT:
        self.validate_create(data)
        values = self._model_dump(data)
        if self.unique_fields:
            await self._check_unique(session, values)
        model = self.model(**values)
        session.add(model)

        async def _write() -> ModelT:
            await session.flush()
            await self.on_create(session, model, data)
            await session.flush()
            return model

        model = await self._write_or_conflict(
            session, _write, lambda: self._check_unique(session, values)
        )
        return await self._finalize(session, model)

    async def update(self, session: AsyncSession, id: int, data: CreateT) -> ModelT:  # noqa: A002
        model = await self._load_or_404(session, id)
        self.validate_update(model, data)
        values = self._model_dump(data)
        if self.unique_fields:
            await self._check_unique(session, values, exclude_id=id)
        self._apply_update(model, data)

        async def _write() -> ModelT:
            await session.flush()
            await self.on_update(session, model, data)
            await session.flush()
            return model

        model = await self._write_or_conflict(
            session, _write, lambda: self._check_unique(session, values, exclude_id=id)
        )
        return await self._finalize(session, model)

    async def patch(self, session: AsyncSession, id: int, data: PatchT) -> ModelT:  # noqa: A002
        model = await self._load_or_404(session, id)
        self.validate_patch(model, data)
        # Capture effective values upfront: after a rollback the model is
        # expired and re-reading its attributes would lazy-load in async.
        effective_values = self._effective_unique_values(model, data) if self.unique_fields else {}
        if self.unique_fields:
            await self._check_unique(session, effective_values, exclude_id=id)
        self._apply_patch(model, data)

        async def _write() -> ModelT:
            await session.flush()
            return model

        model = await self._write_or_conflict(
            session,
            _write,
            lambda: self._check_unique(session, effective_values, exclude_id=id),
        )
        return await self._finalize(session, model)

    async def delete(self, session: AsyncSession, id: int) -> None:  # noqa: A002
        model = await self._load_or_404(session, id)
        await self.before_delete(session, model)
        await session.delete(model)
        await session.flush()

    # -- hooks (override per entity) --

    def validate_create(self, data: CreateT) -> None:
        pass

    def validate_update(self, model: ModelT, data: CreateT) -> None:
        pass

    def validate_patch(self, model: ModelT, data: PatchT) -> None:
        pass

    async def before_delete(self, session: AsyncSession, model: ModelT) -> None:
        pass

    async def on_create(self, session: AsyncSession, model: ModelT, data: CreateT) -> None:
        pass

    async def on_update(self, session: AsyncSession, model: ModelT, data: CreateT) -> None:
        pass

    def _apply_patch(self, model: ModelT, data: PatchT) -> None:
        for key, value in self._patch_dump(data).items():
            setattr(model, key, value)

    # -- internals --

    def _apply_update(self, model: ModelT, data: CreateT) -> None:
        for key, value in self._model_dump(data).items():
            setattr(model, key, value)

    def _model_dump(self, data: BaseModel) -> dict[str, object]:
        return {
            key: value
            for key, value in data.model_dump().items()
            if key not in self.non_column_fields
        }

    def _patch_dump(self, data: BaseModel) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in data.model_dump(exclude_unset=True).items():
            if key in self.non_column_fields or value is None:
                continue
            if value == "" and key in self.patch_nullable_fields:
                value = None
            result[key] = value
        return result

    def _effective_unique_values(
        self, model: ModelT, data: PatchT
    ) -> dict[str, object]:
        patch_dump = data.model_dump(exclude_unset=True)
        return {
            field: patch_dump[field]
            if field in patch_dump and patch_dump[field] is not None
            else getattr(model, field)
            for field in self.unique_fields
        }

    async def _load_or_404(self, session: AsyncSession, id: int) -> ModelT:  # noqa: A002
        stmt = select(self.model).where(self.model.id == id)  # type: ignore[attr-defined]
        if self.load_options:
            stmt = stmt.options(*self.load_options)
        result = await session.execute(stmt)
        model = result.scalar_one_or_none()
        if model is None:
            name = self.not_found_name or self.model.__name__
            raise CrudNotFoundError(f"{name} not found")
        return model

    async def _finalize(self, session: AsyncSession, model: ModelT) -> ModelT:
        if self.load_options:
            return await self._load_or_404(session, model.id)  # type: ignore[attr-defined]
        await session.refresh(model)
        return model

    async def _check_unique(
        self, session: AsyncSession, values: Mapping[str, object], exclude_id: int | None = None
    ) -> None:
        stmt = select(self.model.id).where(  # type: ignore[attr-defined]
            *(
                getattr(self.model, field) == values.get(field)
                for field in self.unique_fields
            )
        )
        if exclude_id is not None:
            stmt = stmt.where(self.model.id != exclude_id)  # type: ignore[attr-defined]
        if (await session.execute(stmt)).scalar_one_or_none() is not None:
            detail = self.unique_detail or f"{self.model.__name__} already exists"
            raise CrudConflictError(detail)

    async def _write_or_conflict(
        self,
        session: AsyncSession,
        write: Callable[[], Awaitable[ModelT]],
        check_conflict: Callable[[], Awaitable[None]],
    ) -> ModelT:
        """Run a write, converting a unique-index race into a clean conflict.

        Only an integrity failure that leaves the unique tuple taken is a
        conflict; anything else is re-raised, not masked.
        """
        try:
            return await write()
        except IntegrityError:
            if not self.unique_fields:
                raise
            await session.rollback()
            await check_conflict()
            raise

    def _apply_list_filters(
        self, stmt: Select[tuple[ModelT]], filters: Mapping[str, FilterValue]
    ) -> Select[tuple[ModelT]]:
        for fd in self.list_filters:
            value = filters.get(fd.param)
            if value is None or value == "":
                continue
            value = self._convert_filter_value(fd, value)
            conditions = [self._filter_condition(fd, column, value) for column in fd.columns]
            stmt = stmt.where(or_(*conditions) if len(conditions) > 1 else conditions[0])
        return stmt

    @staticmethod
    def _convert_filter_value(fd: FilterDef, value: FilterValue) -> FilterValue:
        if fd.converter is not None:
            try:
                return fd.converter(value)
            except (ValueError, TypeError) as exc:
                raise CrudValidationError(
                    f"Invalid value for filter {fd.param!r}: {value!r}"
                ) from exc
        if (
            isinstance(value, str)
            and issubclass(fd.py_type, enum.Enum)
            and not isinstance(value, fd.py_type)
        ):
            try:
                return fd.py_type(value.strip().upper())
            except ValueError:
                return value
        return value

    @staticmethod
    def _filter_condition(
        fd: FilterDef, column: InstrumentedAttribute[Any], value: FilterValue
    ) -> ColumnElement[bool]:
        if fd.operator == "like":
            return column.like(f"%{value}%")
        if fd.operator == "gte":
            return column >= value
        if fd.operator == "lte":
            return column <= value
        return column == value
