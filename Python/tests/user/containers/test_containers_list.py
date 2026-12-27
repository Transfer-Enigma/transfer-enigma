import pytest
from entrypoints.user.api.v3.containers.get import list_containers
from services.containers.fetch import fetch_containers
from sqlalchemy.ext.asyncio import AsyncSession

from ...factories import ContainerFactory


@pytest.mark.asyncio
async def test_fetch_containers_returns_distinct_pairs_with_max_weight(sqlite_session: AsyncSession):
    sqlite_session.add_all([
        ContainerFactory(size=20, type="DC", weight_from=0, weight_to=24, name="20DC≤24t"),
        ContainerFactory(size=20, type="DC", weight_from=24, weight_to=28, name="20DC 24-28t"),
        ContainerFactory(size=20, type="HC", weight_from=0, weight_to=32, name="20HC≤32t"),
        ContainerFactory(size=40, type="DC", weight_from=0, weight_to=28, name="40DC≤28t"),
        ContainerFactory(size=45, type="RF", weight_from=0, weight_to=30, name="45RF≤30t"),
    ])
    await sqlite_session.flush()

    entries = await fetch_containers(sqlite_session)

    assert [(entry.size, entry.type, entry.designation, entry.max_weight) for entry in entries] == [
        (20, "DC", "20DC", 28.0),
        (20, "HC", "20HC", 32.0),
        (40, "DC", "40DC", 28.0),
        (45, "RF", "45RF", 30.0),
    ]


@pytest.mark.asyncio
async def test_list_containers_handler_returns_catalog(sqlite_session: AsyncSession):
    sqlite_session.add(ContainerFactory(size=20, type="HC", weight_from=28, weight_to=32, name="20HC"))
    await sqlite_session.flush()

    entries = await list_containers(auth=None, db_session=sqlite_session)  # type: ignore[arg-type]

    assert entries[0].designation == "20HC"
    assert entries[0].max_weight == 32.0
