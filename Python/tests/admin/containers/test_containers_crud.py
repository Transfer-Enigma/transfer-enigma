from fastapi import FastAPI, HTTPException

import httpx
import pytest
from entrypoints.admin.api.data_browser import router as data_browser_router
from entrypoints.admin.dependencies.auth import request_auth
from entrypoints.admin.schemas.data_browser import ContainerCreate, ContainerPatch
from pydantic import ValidationError
from services.crud.containers import crud_containers
from shared.database import Database, get_database
from shared.orm.container import ContainerModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...factories import CompanyFactory, ContainerFactory, PointFactory, PriceFactory, RouteFactory


def _payload(**overrides) -> ContainerCreate:
    data = {"size": 40, "weight_from": 0, "weight_to": 28, "name": "40DC≤28t", "type": "DC"}
    data.update(overrides)
    return ContainerCreate(**data)


@pytest.mark.asyncio
async def test_create_container_round_trip(sqlite_session: AsyncSession):
    created = await crud_containers.create(sqlite_session, _payload())

    assert created.size == 40
    assert created.type == "DC"
    stored = (await sqlite_session.execute(select(ContainerModel))).scalar_one()
    assert stored.name == "40DC≤28t"
    assert stored.type == "DC"


@pytest.mark.asyncio
async def test_duplicate_uid_is_rejected_with_409_on_create(sqlite_session: AsyncSession):
    await crud_containers.create(sqlite_session, _payload())

    with pytest.raises(HTTPException) as exc_info:
        await crud_containers.create(sqlite_session, _payload(name="Another name"))

    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_duplicate_uid_is_rejected_with_409_on_update_and_patch(sqlite_session: AsyncSession):
    await crud_containers.create(sqlite_session, _payload())
    second = await crud_containers.create(
        sqlite_session, _payload(size=20, weight_to=24, name="20DC≤24t")
    )

    with pytest.raises(HTTPException) as exc_info:
        await crud_containers.update(
            sqlite_session,
            second.id,
            _payload(name="Renamed"),
        )
    assert exc_info.value.status_code == 409

    with pytest.raises(HTTPException) as exc_info:
        await crud_containers.patch(
            sqlite_session,
            second.id,
            ContainerPatch(size=40, weight_from=0, weight_to=28),
        )
    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_same_uid_update_of_the_row_itself_is_allowed(sqlite_session: AsyncSession):
    created = await crud_containers.create(sqlite_session, _payload())

    renamed = await crud_containers.patch(sqlite_session, created.id, ContainerPatch(name="Renamed 40DC"))

    assert renamed.name == "Renamed 40DC"


def test_create_and_patch_accept_free_form_container_type():
    assert _payload(type="RF").type == "RF"
    assert _payload(type=" rf ").type == "RF"
    assert _payload(size=20, type="hc").type == "HC"
    assert ContainerPatch(type="rf").type == "RF"


@pytest.mark.parametrize("value", ["X-X", "TOOLONGG", "", "R F"])
def test_create_and_patch_reject_invalid_container_type(value):
    with pytest.raises(ValidationError):
        _payload(type=value)
    with pytest.raises(ValidationError):
        ContainerPatch(type=value)


@pytest.mark.asyncio
async def test_list_filter_rejects_unknown_container_type_with_422(sqlite_db: Database):
    app = FastAPI()
    app.include_router(data_browser_router)
    app.dependency_overrides[request_auth] = lambda: None
    app.dependency_overrides[get_database] = lambda: sqlite_db

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        invalid = await client.get("/db/containers", params={"type": "X-X"})
        too_long = await client.get("/db/containers", params={"type": "TOOLONGG"})
        valid = await client.get("/db/containers", params={"type": "RF"})
        lowercase = await client.get("/db/containers", params={"type": "dc"})

    assert invalid.status_code == 422
    assert too_long.status_code == 422
    assert valid.status_code == 200
    assert valid.json() == []
    assert lowercase.status_code == 200


@pytest.mark.asyncio
async def test_delete_container_in_use_is_409(sqlite_session: AsyncSession):
    container = ContainerFactory(size=40, type="DC", weight_from=0, weight_to=28, name="40DC≤28t")
    company = CompanyFactory()
    start_point = PointFactory(city="Alpha")
    end_point = PointFactory(city="Beta")
    route = RouteFactory(company=company, start_point=start_point, end_point=end_point)
    sqlite_session.add_all([container, company, start_point, end_point, route])
    await sqlite_session.flush()
    sqlite_session.add(PriceFactory(route=route, container=container))
    await sqlite_session.flush()

    with pytest.raises(HTTPException) as exc_info:
        await crud_containers.delete(sqlite_session, container.id)

    assert exc_info.value.status_code == 409
    stored = await sqlite_session.get(ContainerModel, container.id)
    assert stored is not None


@pytest.mark.asyncio
async def test_delete_container_referenced_twice_is_409(sqlite_session: AsyncSession):
    container = ContainerFactory(size=40, type="DC", weight_from=0, weight_to=28, name="40DC≤28t")
    company = CompanyFactory()
    start_point = PointFactory(city="Alpha")
    end_point = PointFactory(city="Beta")
    routes = [
        RouteFactory(company=company, start_point=start_point, end_point=end_point) for _ in range(2)
    ]
    sqlite_session.add_all([container, company, start_point, end_point, *routes])
    await sqlite_session.flush()
    sqlite_session.add_all(
        [PriceFactory(route=route, container=container) for route in routes]
    )
    await sqlite_session.flush()

    with pytest.raises(HTTPException) as exc_info:
        await crud_containers.delete(sqlite_session, container.id)

    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_delete_unused_container_succeeds(sqlite_session: AsyncSession):
    created = await crud_containers.create(sqlite_session, _payload())

    await crud_containers.delete(sqlite_session, created.id)
    await sqlite_session.flush()

    stored = (await sqlite_session.execute(select(ContainerModel))).scalars().all()
    assert stored == []
