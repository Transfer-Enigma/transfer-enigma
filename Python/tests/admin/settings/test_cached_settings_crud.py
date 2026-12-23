import copy
from unittest.mock import patch

import pytest
from data.cache.storage import LocalStorage
from data.settings.cached import get_setting_cached
from services.cache.registry import CacheRegistry
from services.crud.base import WriteEvent
from services.crud.settings import crud_settings
from shared.database import Database
from shared.models.cache import CacheEntity
from shared.models.crud.settings import SettingCreate, SettingPatch
from shared.models.settings import SettingType
from shared.orm.cache_policy import CachePolicyModel
from shared.orm.setting import SettingModel
from sqlalchemy.ext.asyncio import AsyncSession


async def _registry(sqlite_db: Database, sqlite_session: AsyncSession, *, enabled: bool = True):
    sqlite_session.add(
        CachePolicyModel(
            source=None, entity=CacheEntity.SETTINGS.value, enabled=enabled, ttl=60
        )
    )
    await sqlite_session.commit()
    registry = CacheRegistry(storage=LocalStorage())
    with patch("services.cache.registry.get_database", return_value=sqlite_db):
        await registry.load()
    return registry


def _patch_registries(monkeypatch, registry: CacheRegistry) -> None:
    monkeypatch.setattr("services.crud.cached.get_cache_registry", lambda: registry)
    monkeypatch.setattr("data.settings.cached.get_cache_registry", lambda: registry)


@pytest.mark.asyncio
async def test_create_sync_writes_cache_for_consumers(sqlite_db, sqlite_session, monkeypatch):
    registry = await _registry(sqlite_db, sqlite_session)
    _patch_registries(monkeypatch, registry)

    created = await crud_settings.create(
        sqlite_session,
        SettingCreate(group="g1", name="n1", value_type=SettingType.INT, value="42"),
    )
    await crud_settings.sync_cache(WriteEvent("create", None, created))

    item = await get_setting_cached("g1", "n1", session=sqlite_session)
    assert item is not None
    assert item.value == 42

    # Canonical SettingItem shape (same as pre-existing readers/writers).
    raw = await registry.backend(CacheEntity.SETTINGS).get("g1", "n1")
    assert raw == {
        "group": "g1",
        "name": "n1",
        "value_type": "INT",
        "value": 42,
        "locked": False,
    }

    # The cache now serves the value even without the DB row.
    await sqlite_session.delete(created)
    await sqlite_session.commit()
    item = await get_setting_cached("g1", "n1", session=sqlite_session)
    assert item is not None
    assert item.value == 42


@pytest.mark.asyncio
async def test_update_rename_moves_cache_key(sqlite_db, sqlite_session, monkeypatch):
    registry = await _registry(sqlite_db, sqlite_session)
    _patch_registries(monkeypatch, registry)
    backend = registry.backend(CacheEntity.SETTINGS)

    created = await crud_settings.create(
        sqlite_session,
        SettingCreate(group="g1", name="n1", value_type=SettingType.INT, value="1"),
    )
    await crud_settings.sync_cache(WriteEvent("create", None, created))
    before = copy.copy(created)

    updated = await crud_settings.update(
        sqlite_session,
        created.id,
        SettingCreate(group="g2", name="n1", value_type=SettingType.INT, value="7"),
    )
    await crud_settings.sync_cache(WriteEvent("update", before, updated))

    assert await backend.get("g1", "n1") is None
    item = await get_setting_cached("g2", "n1", session=sqlite_session)
    assert item is not None
    assert item.value == 7


@pytest.mark.asyncio
async def test_patch_and_delete_sync(sqlite_db, sqlite_session, monkeypatch):
    registry = await _registry(sqlite_db, sqlite_session)
    _patch_registries(monkeypatch, registry)
    backend = registry.backend(CacheEntity.SETTINGS)

    created = await crud_settings.create(
        sqlite_session,
        SettingCreate(group="g", name="n", value_type=SettingType.STRING, value="v1"),
    )
    await crud_settings.sync_cache(WriteEvent("create", None, created))
    before = copy.copy(created)

    patched = await crud_settings.patch(
        sqlite_session, created.id, SettingPatch(value="v2")
    )
    await crud_settings.sync_cache(WriteEvent("patch", before, patched))
    item = await get_setting_cached("g", "n", session=sqlite_session)
    assert item is not None
    assert item.value == "v2"

    before_delete = copy.copy(patched)
    await crud_settings.delete(sqlite_session, created.id)
    await crud_settings.sync_cache(WriteEvent("delete", before_delete, None))
    assert await backend.get("g", "n") is None


@pytest.mark.asyncio
async def test_disabled_policy_writes_nothing(sqlite_db, sqlite_session, monkeypatch):
    registry = await _registry(sqlite_db, sqlite_session, enabled=False)
    _patch_registries(monkeypatch, registry)

    created = await crud_settings.create(
        sqlite_session,
        SettingCreate(group="g", name="n", value_type=SettingType.STRING, value="v1"),
    )
    await crud_settings.sync_cache(WriteEvent("create", None, created))

    # Reads fall through to the DB.
    item = await get_setting_cached("g", "n", session=sqlite_session)
    assert item is not None
    assert item.value == "v1"


@pytest.mark.asyncio
async def test_setting_get_populates_cache(sqlite_db, sqlite_session, monkeypatch):
    registry = await _registry(sqlite_db, sqlite_session)
    _patch_registries(monkeypatch, registry)
    backend = registry.backend(CacheEntity.SETTINGS)

    row = SettingModel(
        group="populated", name="key", value_type=SettingType.STRING, value="warm"
    )
    sqlite_session.add(row)
    await sqlite_session.flush()

    await crud_settings.get(sqlite_session, row.id)
    assert await backend.get("populated", "key") is not None


@pytest.mark.asyncio
async def test_get_with_disabled_policy_does_not_serialize(sqlite_db, sqlite_session, monkeypatch):
    # A legacy row whose stored value is invalid for its type must still be
    # readable when the cache policy is disabled (no DTO conversion runs).
    registry = await _registry(sqlite_db, sqlite_session, enabled=False)
    _patch_registries(monkeypatch, registry)

    row = SettingModel(
        group="legacy", name="broken", value_type=SettingType.INT, value="not-an-int"
    )
    sqlite_session.add(row)
    await sqlite_session.flush()

    got = await crud_settings.get(sqlite_session, row.id)
    assert got.value == "not-an-int"
