import datetime

import pytest
from services.crud.cache_policies import crud_cache_policies
from services.crud.companies import crud_companies
from services.crud.containers import crud_containers
from services.crud.drop_off import crud_drop_off
from services.crud.exceptions import (
    CrudForbiddenError,
    CrudNotFoundError,
    CrudValidationError,
)
from services.crud.points import crud_points
from services.crud.route_segments import crud_route_segments
from services.crud.services import crud_services
from services.crud.settings import crud_settings
from shared.models.crud.cache_policies import CachePolicyPatch
from shared.models.crud.companies import CompanyCreate, CompanyPatch
from shared.models.crud.containers import ContainerCreate, ContainerPatch
from shared.models.crud.drop_off import DropOffCreate, DropOffPatch
from shared.models.crud.points import PointCreate, PointPatch
from shared.models.crud.route_segments import RouteSegmentCreate
from shared.models.crud.services import ServiceCreate, ServicePatch
from shared.models.crud.settings import SettingCreate, SettingPatch
from shared.models.settings import SettingType
from shared.orm.cache_policy import CachePolicyModel
from shared.orm.container import ContainerType
from shared.orm.setting import SettingModel
from sqlalchemy.ext.asyncio import AsyncSession


@pytest.mark.asyncio
async def test_company_round_trip_and_like_filter(sqlite_session: AsyncSession):
    created = await crud_companies.create(sqlite_session, CompanyCreate(name="  Acme "))
    assert created.name == "Acme"

    await crud_companies.create(sqlite_session, CompanyCreate(name="Other"))
    found = await crud_companies.list(sqlite_session, {"q": "acm"})
    assert [row.name for row in found] == ["Acme"]

    patched = await crud_companies.patch(
        sqlite_session, created.id, CompanyPatch(name="  Beta ")
    )
    assert patched.name == "Beta"

    with pytest.raises(CrudNotFoundError):
        await crud_companies.get(sqlite_session, 9999)

    await crud_companies.delete(sqlite_session, created.id)
    with pytest.raises(CrudNotFoundError):
        await crud_companies.get(sqlite_session, created.id)


@pytest.mark.asyncio
async def test_point_create_strips_optional_fields(sqlite_session: AsyncSession):
    created = await crud_points.create(
        sqlite_session,
        PointCreate(city=" Vladivostok ", country=" RU ", RU_city=" Владивосток "),
    )
    assert created.city == "Vladivostok"
    assert created.country == "RU"
    assert created.RU_city == "Владивосток"
    assert created.RU_country is None


@pytest.mark.asyncio
async def test_container_typed_enum_and_filter(sqlite_session: AsyncSession):
    await crud_containers.create(
        sqlite_session,
        ContainerCreate(size=20, weight_from=1, weight_to=2, name="Dry", type="dc"),
    )
    high = await crud_containers.create(
        sqlite_session,
        ContainerCreate(size=40, weight_from=1, weight_to=2, name="High", type=ContainerType.HC),
    )
    assert high.type is ContainerType.HC

    by_enum = await crud_containers.list(sqlite_session, {"type": ContainerType.HC})
    by_name = await crud_containers.list(sqlite_session, {"type": "hc"})
    assert [row.id for row in by_enum] == [row.id for row in by_name] == [high.id]

    patched = await crud_containers.patch(
        sqlite_session, high.id, ContainerPatch(type="dc")
    )
    assert patched.type is ContainerType.DC


@pytest.mark.asyncio
async def test_service_list_matches_internal_name(sqlite_session: AsyncSession):
    await crud_services.create(
        sqlite_session,
        ServiceCreate(name="Plain", internal_name="needle-internal", description="d"),
    )
    found = await crud_services.list(sqlite_session, {"q": "needle"})
    assert [row.internal_name for row in found] == ["needle-internal"]

    patched = await crud_services.patch(
        sqlite_session, found[0].id, ServicePatch(mandatory=True)
    )
    assert patched.mandatory is True


@pytest.mark.asyncio
async def test_drop_off_normalizes_currency_and_dates(sqlite_session: AsyncSession):
    created = await crud_drop_off.create(
        sqlite_session,
        DropOffCreate(
            container_id=1,
            company_id=2,
            start_point_id=1,
            end_point_id=2,
            effective_from="2026-01-01",
            effective_to="2026-02-01",
            currency=" usd ",
        ),
    )
    assert created.currency == "USD"
    # The ORM columns are DateTime, so sqlite returns datetimes at midnight.
    assert created.effective_from.date() == datetime.date(2026, 1, 1)

    patched = await crud_drop_off.patch(
        sqlite_session, created.id, DropOffPatch(price=5)
    )
    assert patched.price == 5


@pytest.mark.asyncio
async def test_setting_value_validation_and_locked_rules(sqlite_session: AsyncSession):
    with pytest.raises(CrudValidationError):
        await crud_settings.create(
            sqlite_session,
            SettingCreate(group="g", name="n", value_type=SettingType.INT, value="abc"),
        )

    locked = SettingModel(
        group="locked_group",
        name="locked_key",
        value_type=SettingType.STRING,
        value="v1",
        locked=True,
    )
    sqlite_session.add(locked)
    await sqlite_session.flush()

    with pytest.raises(CrudForbiddenError):
        await crud_settings.patch(
            sqlite_session, locked.id, SettingPatch(name="renamed")
        )
    patched = await crud_settings.patch(
        sqlite_session, locked.id, SettingPatch(value="v2")
    )
    assert patched.value == "v2"
    with pytest.raises(CrudForbiddenError):
        await crud_settings.delete(sqlite_session, locked.id)


@pytest.mark.asyncio
async def test_cache_policy_patch(sqlite_session: AsyncSession):
    policy = CachePolicyModel(source="fesco", entity="routes", enabled=True, ttl=10)
    sqlite_session.add(policy)
    await sqlite_session.flush()

    patched = await crud_cache_policies.patch(
        sqlite_session, policy.id, CachePolicyPatch(ttl=99)
    )
    assert patched.ttl == 99
    assert patched.enabled is True


@pytest.mark.asyncio
async def test_route_segment_create_loads_nested_collections(sqlite_session: AsyncSession):
    company = await crud_companies.create(sqlite_session, CompanyCreate(name="Carrier"))
    start = await crud_points.create(
        sqlite_session, PointCreate(city="Alpha", country="AA")
    )
    end = await crud_points.create(sqlite_session, PointCreate(city="Beta", country="BB"))
    container = await crud_containers.create(
        sqlite_session,
        ContainerCreate(size=20, weight_from=1, weight_to=2, name="Dry", type="DC"),
    )
    service = await crud_services.create(
        sqlite_session,
        ServiceCreate(name="Lift", internal_name="lift", description="d"),
    )

    created = await crud_route_segments.create(
        sqlite_session,
        RouteSegmentCreate(
            company_id=company.id,
            start_point_id=start.id,
            end_point_id=end.id,
            effective_from="2026-01-01",
            effective_to="2026-12-31",
            type="sea",
            container_transfer_terms="fifo",
            container_shipment_terms="fob",
            container_owner="coc",
            prices=[{"container_id": container.id, "value": 10, "currency": "usd"}],
            services=[{"service_id": service.id, "currency": "eur", "price": 3}],
        ),
    )
    assert created.prices[0].currency == "USD"
    assert created.services[0].currency == "EUR"

    fetched = await crud_route_segments.list(sqlite_session, {"type": "sea"})
    assert [row.id for row in fetched] == [created.id]


@pytest.mark.asyncio
async def test_patch_empty_string_clears_nullable_fields(sqlite_session: AsyncSession):
    point = await crud_points.create(
        sqlite_session,
        PointCreate(city="Alpha", country="AA", RU_city="Альфа"),
    )
    cleared = await crud_points.patch(sqlite_session, point.id, PointPatch(RU_city="  "))
    assert cleared.RU_city is None

    restored = await crud_points.patch(sqlite_session, point.id, PointPatch(RU_city=" снова "))
    assert restored.RU_city == "снова"
    # Explicit null keeps the current value (master semantics).
    kept = await crud_points.patch(sqlite_session, point.id, PointPatch(RU_city=None))
    assert kept.RU_city == "снова"

    setting = await crud_settings.create(
        sqlite_session,
        SettingCreate(
            group="g",
            name="n",
            description="about",
            value_type=SettingType.STRING,
            value="v1",
        ),
    )
    cleared_setting = await crud_settings.patch(
        sqlite_session, setting.id, SettingPatch(description="", value="")
    )
    assert cleared_setting.description is None
    assert cleared_setting.value is None
