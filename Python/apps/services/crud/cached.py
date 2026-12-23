import logging
from typing import ClassVar, cast

from pydantic import BaseModel
from services.cache.backend import CacheBackend
from services.cache.registry import get_cache_registry
from services.crud.base import CRUDBase, WriteEvent
from shared.database import Base
from shared.models.cache import CacheEntity

logger = logging.getLogger(__name__)


class CachedCRUDBase[ModelT: Base, CreateT: BaseModel, PatchT: BaseModel](
    CRUDBase[ModelT, CreateT, PatchT]
):
    """CRUDBase with a DTO write-through cache for committed writes.

    Reads are not cached at this layer (the entity stays authoritative in
    the DB); the entrypoint calls :meth:`sync_cache` after the transaction
    commits (via the factory ``on_write`` hook), which writes the entity's
    cache DTO through the policy backend — the same pydantic shape existing
    readers already consume. Without an enabled cache policy every
    operation is a no-op. Cache failures never break CRUD.
    """

    cache_entity: ClassVar[CacheEntity]

    def _backend(self) -> CacheBackend:
        return get_cache_registry().backend(self.cache_entity)

    def cache_parts(self, model: ModelT) -> tuple[str, ...]:
        return (str(cast(int, model.id)),)  # type: ignore[attr-defined]

    def _to_cache_dto(self, model: ModelT) -> BaseModel:
        raise NotImplementedError("CachedCRUDBase subclasses must define _to_cache_dto")

    async def sync_cache(self, event: WriteEvent[ModelT]) -> None:
        """Apply a committed write to the cache (called by the entrypoint hook)."""
        backend = self._backend()
        if event.action == "delete":
            if event.old is not None:
                await self._delete_cached(backend, event.old)
        elif event.new is not None:
            await self._set_cached(backend, event.new)
            if event.old is not None and self.cache_parts(event.old) != self.cache_parts(event.new):
                await self._delete_cached(backend, event.old)

    async def _set_cached(self, backend: CacheBackend, model: ModelT) -> None:
        if backend.ttl() is None:
            return
        await backend.set(*self.cache_parts(model), data=self._to_cache_dto(model), dump=True)

    async def _delete_cached(self, backend: CacheBackend, model: ModelT) -> None:
        try:
            await backend.delete(*self.cache_parts(model))
        except Exception:
            logger.exception("Failed to delete cached %s", self.model.__name__)
