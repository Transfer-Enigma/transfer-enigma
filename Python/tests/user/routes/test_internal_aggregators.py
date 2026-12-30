import datetime
from unittest.mock import patch

import pytest
from data.internal.aggregators.containers import get_containers, search_container_ids
from data.internal.aggregators.routes import find_all_paths, process_results
from shared.database import Database
from shared.models.route_entities import ContainerItem
from shared.models.setting import SettingItem
from shared.orm.route import ContainerOwner, RouteType
from shared.orm.setting import SettingType

from ...factories import (
    CompanyFactory,
    ContainerFactory,
    DropFactory,
    PointFactory,
    PriceFactory,
    RouteFactory,
    ServiceFactory,
    ServicePriceFactory,
)


def _seed_id_counter():
    counter = 0
    while True:
        counter += 1
        yield counter


_id_counter = _seed_id_counter()


def _unique_point(**kwargs) -> dict:
    n = next(_id_counter)
    overrides = {
        "city": f"City{n}",
        "country": f"CO{n}",
        "RU_city": f"Город{n}",
        "RU_country": f"Страна{n}",
    }
    overrides.update(kwargs)
    return overrides


async def _seed_basic_data(session):
    company = CompanyFactory(name="TestRailCo")
    point_a = PointFactory(**_unique_point())
    point_b = PointFactory(**_unique_point())
    container = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type="DC")

    session.add_all([company, point_a, point_b, container])
    await session.flush()
    return company, point_a, point_b, container


@pytest.mark.asyncio
async def test_get_containers(sqlite_db: Database):
    c1 = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type="DC")
    c2 = ContainerFactory(size=40, weight_from=0, weight_to=28000, name="40DC", type="DC")

    async with sqlite_db.session_context() as session:
        session.add_all([c1, c2])
        await session.commit()

    with patch("data.internal.aggregators.containers.get_database", return_value=sqlite_db):
        result = await get_containers(datetime.date(2024, 6, 15), "1", "2")

    result_list = list(result)
    assert len(result_list) == 2
    sizes = {c.size for c in result_list}
    assert sizes == {20, 40}


def test_search_container_ids_edge():
    containers = [
        ContainerItem(id=1, size=20, weight_from=0, weight_to=28000, name="20DC", type="DC"),
        ContainerItem(id=2, size=20, weight_from=28001, weight_to=50000, name="20DC", type="DC"),
        ContainerItem(id=3, size=40, weight_from=0, weight_to=28000, name="40DC", type="DC"),
        ContainerItem(id=4, size=40, weight_from=28001, weight_to=50000, name="40DC", type="DC"),
    ]

    assert search_container_ids(containers, weight=0, container_type="20DC") == [1]
    assert search_container_ids(containers, weight=28000, container_type="20DC") == [1]
    assert search_container_ids(containers, weight=28001, container_type="20DC") == [2]
    assert search_container_ids(containers, weight=50000, container_type="40DC") == [4]
    assert search_container_ids(containers, weight=50001, container_type="40DC") == []
    assert search_container_ids(containers, weight=20000, container_type="30DC") == []
    assert search_container_ids(containers, weight=-1, container_type="20DC") == []


def test_search_container_ids():
    containers = [
        ContainerItem(id=1, size=20, weight_from=0, weight_to=28000, name="20DC", type="DC"),
        ContainerItem(id=2, size=20, weight_from=28001, weight_to=50000, name="20DC", type="DC"),
        ContainerItem(id=3, size=40, weight_from=0, weight_to=28000, name="40DC", type="DC"),
    ]

    assert search_container_ids(containers, weight=20000, container_type="20DC") == [1]
    assert search_container_ids(containers, weight=30000, container_type="20DC") == [2]
    assert search_container_ids(containers, weight=20000, container_type="40DC") == [3]
    assert search_container_ids(containers, weight=100000, container_type="20DC") == []


@pytest.mark.asyncio
async def test_find_all_paths_rail(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, container = await _seed_basic_data(session)

        route_model = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
        )
        session.add(route_model)
        await session.flush()

        price = PriceFactory(route_id=route_model.id, container_id=container.id)
        session.add(price)
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    assert len(routes) == 1
    route = routes[0]
    assert len(route.segments) == 1
    assert route.segments[0].type == "RAIL"
    assert route.segments[0].company == "TestRailCo"


@pytest.mark.asyncio
async def test_find_all_paths_sea(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, container = await _seed_basic_data(session)

        route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            type=RouteType.SEA,
        )
        session.add(route)
        await session.flush()

        price = PriceFactory(route_id=route.id, container_id=container.id)
        session.add(price)
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    assert len(routes) == 1
    assert routes[0].segments[0].type == "SEA"


@pytest.mark.asyncio
async def test_find_all_paths_sea_rail_same_company_coc(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, container = await _seed_basic_data(session)

        drop_point = PointFactory(**_unique_point())
        session.add(drop_point)
        await session.flush()

        sea_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=drop_point.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=drop_point.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([sea_route, rail_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        session.add_all([price_sea, price_rail])
        await session.flush()

        drop = DropFactory(
            company_id=company.id,
            container_id=container.id,
            start_point_id=drop_point.id,
            end_point_id=point_b.id,
        )
        session.add(drop)
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    assert len(routes) >= 1
    result_route = routes[0]
    assert len(result_route.segments) == 2
    assert result_route.segments[0].type == "SEA"
    assert result_route.segments[1].type == "RAIL"


@pytest.mark.asyncio
async def test_find_all_paths_expired_route(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, container = await _seed_basic_data(session)

        route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            effective_from=datetime.date(2023, 1, 1),
            effective_to=datetime.date(2023, 12, 31),
        )
        session.add(route)
        await session.flush()

        price = PriceFactory(route_id=route.id, container_id=container.id)
        session.add(price)
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    assert len(routes) == 0


@pytest.mark.asyncio
async def test_find_all_paths_no_matching_container(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, container = await _seed_basic_data(session)

        route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
        )
        session.add(route)
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[999],
        )

    routes = list(result)
    assert len(routes) == 1
    assert routes[0].segments[0].prices == []


@pytest.mark.asyncio
async def test_find_all_paths_sea_rail_different_company_soc(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company_a = CompanyFactory(name="SeaCo")
        company_b = CompanyFactory(name="RailCo")
        point_a = PointFactory(**_unique_point())
        point_mid = PointFactory(**_unique_point())
        point_b = PointFactory(**_unique_point())
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type="DC")
        session.add_all([company_a, company_b, point_a, point_mid, point_b, container])
        await session.flush()

        sea_route = RouteFactory(
            company_id=company_a.id,
            start_point_id=point_a.id,
            end_point_id=point_mid.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=company_b.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.SOC,
            is_through=False,
        )
        session.add_all([sea_route, rail_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        session.add_all([price_sea, price_rail])
        await session.flush()

        drop = DropFactory(
            company_id=company_a.id,
            container_id=container.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
        )
        session.add(drop)
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    assert len(routes) >= 1
    route = routes[0]
    assert len(route.segments) == 2
    assert route.segments[0].type == "SEA"
    assert route.segments[0].company == "SeaCo"
    assert route.segments[1].type == "RAIL"
    assert route.segments[1].company == "RailCo"


@pytest.mark.asyncio
async def test_find_all_paths_sea_rail_same_company_soc(sqlite_db: Database):
    """Check regressions of bug#135"""
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, container = await _seed_basic_data(session)

        point_mid = PointFactory(**_unique_point())
        session.add(point_mid)
        await session.flush()

        sea_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_mid.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.SOC,
            is_through=False,
        )
        session.add_all([sea_route, rail_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        session.add_all([price_sea, price_rail])
        await session.flush()

        drop = DropFactory(
            company_id=company.id,
            container_id=container.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
        )
        session.add(drop)
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    assert len(routes) >= 1
    result_route = routes[0]
    assert len(result_route.segments) == 2
    assert result_route.segments[0].type == "SEA"
    assert result_route.segments[1].type == "RAIL"
    assert result_route.segments[1].container_owner == "SOC"


@pytest.mark.asyncio
async def test_find_all_paths_no_data(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        await _seed_basic_data(session)
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=999,
            end_point_id=998,
            container_ids=[999],
        )

    routes = list(result)
    assert len(routes) == 0


@pytest.mark.asyncio
async def test_find_all_paths_sea_rail_with_drop_price(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="DropCo")
        point_a = PointFactory(**_unique_point())
        point_mid = PointFactory(**_unique_point())
        point_b = PointFactory(**_unique_point())
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000)
        session.add_all([company, point_a, point_mid, point_b, container])
        await session.flush()

        sea_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_mid.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([sea_route, rail_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        session.add_all([price_sea, price_rail])
        await session.flush()

        drop = DropFactory(
            company_id=company.id,
            container_id=container.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
            price=999.0,
        )
        session.add(drop)
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    assert len(routes) >= 1
    route = routes[0]
    assert route.drop is not None
    assert route.drop.price == 999.0


@pytest.mark.asyncio
async def test_find_all_paths_with_dropp_off_point(sqlite_db: Database):
    """Sea route has a dropp_off_point_id set. The sea+rail join requires
    SeaRoute.dropp_off_point_id == RailRoute.end_point_id, so the rail route
    must end at the drop-off point."""
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="DroppCo")
        point_a = PointFactory(**_unique_point())
        point_mid = PointFactory(**_unique_point())
        point_dropp = PointFactory(**_unique_point())
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000)
        session.add_all([company, point_a, point_mid, point_dropp, container])
        await session.flush()

        sea_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_mid.id,
            dropp_off_point_id=point_dropp.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
        )
        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_mid.id,
            end_point_id=point_dropp.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
        )
        session.add_all([sea_route, rail_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        session.add_all([price_sea, price_rail])
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_dropp.id,
            container_ids=[container.id],
        )

    routes = list(result)
    assert len(routes) >= 1
    route = routes[0]
    assert len(route.segments) == 2
    assert route.segments[0].type == "SEA"
    assert route.segments[1].type == "RAIL"


@pytest.mark.asyncio
async def test_find_all_paths_loads_only_pool_container_prices(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, dc_container = await _seed_basic_data(session)
        hc_container = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20HC", type="HC")
        session.add(hc_container)
        await session.flush()

        route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
        )
        session.add(route)
        await session.flush()
        session.add_all([
            PriceFactory(route_id=route.id, container_id=dc_container.id, value=100.0),
            PriceFactory(route_id=route.id, container_id=hc_container.id, value=90.0),
        ])
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[dc_container.id],
        )

    routes = list(result)
    assert len(routes) == 1
    prices = routes[0].segments[0].prices
    assert [price.value for price in prices] == [100.0]
    assert [price.container.type for price in prices if price.container] == ["DC"]


@pytest.mark.asyncio
async def test_find_all_paths_with_services(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, container = await _seed_basic_data(session)

        route_model = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
        )
        session.add(route_model)
        await session.flush()

        price = PriceFactory(route_id=route_model.id, container_id=container.id)
        session.add(price)
        await session.flush()

        service = ServiceFactory()
        session.add(service)
        await session.flush()

        sp = ServicePriceFactory(
            route_id=route_model.id,
            service_id=service.id,
            container_id=None,
        )
        session.add(sp)
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    assert len(routes) == 1
    route = routes[0]
    assert len(route.services) == 1
    assert route.services[0].name == "Test Service"


def test_process_results_skips_exception():
    result = process_results(
        [ValueError("db error")],
        datetime.date(2024, 6, 15),
        [1],
    )
    assert result == []


def test_process_results_skips_empty():
    result = process_results(
        [[], None, Exception()],
        datetime.date(2024, 6, 15),
        [1],
    )
    assert result == []


def test_process_results_groups_rows_by_segments_collecting_drop_offs():
    sea = RouteFactory(type=RouteType.SEA)
    sea.id = 1
    sea.effective_to = datetime.datetime(2025, 12, 31)
    sea.services = []
    rail = RouteFactory(type=RouteType.RAIL)
    rail.id = 2
    rail.effective_to = datetime.datetime(2025, 12, 31)
    rail.services = []
    dc_drop = DropFactory()
    dc_drop.id = 11
    hc_drop = DropFactory()
    hc_drop.id = 12

    result = process_results(
        [[[sea, rail, dc_drop], [sea, rail, hc_drop], [sea, rail, dc_drop]]],
        datetime.date(2024, 6, 15),
        [1, 2],
    )

    assert len(result) == 1
    segments, drops, may_route_be_invalid, has_drop_slot = result[0]
    assert [segment.id for segment in segments] == [1, 2]
    assert [drop.id for drop in drops] == [dc_drop.id, hc_drop.id]
    assert may_route_be_invalid is False
    assert has_drop_slot is True


def test_process_results_has_drop_slot_accumulates_across_group_rows():
    sea = RouteFactory(type=RouteType.SEA)
    sea.id = 1
    sea.effective_to = datetime.datetime(2025, 12, 31)
    sea.services = []
    rail = RouteFactory(type=RouteType.RAIL)
    rail.id = 2
    rail.effective_to = datetime.datetime(2025, 12, 31)
    rail.services = []
    dc_drop = DropFactory()
    dc_drop.id = 11

    result = process_results(
        [[[sea, rail], [sea, rail, dc_drop]]],
        datetime.date(2024, 6, 15),
        [1, 2],
    )

    assert len(result) == 1
    _segments, drops, _may_be_invalid, has_drop_slot = result[0]
    assert [drop.id for drop in drops] == [dc_drop.id]
    assert has_drop_slot is True


@pytest.mark.asyncio
async def test_find_all_paths_without_container_pool_still_requires_a_price(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, container = await _seed_basic_data(session)

        priced_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
        )
        priceless_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
        )
        session.add_all([priced_route, priceless_route])
        await session.flush()
        session.add(PriceFactory(route_id=priced_route.id, container_id=container.id))
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[],
        )

    routes = list(result)
    assert [route.segments[0].id for route in routes] == [priced_route.id]


@pytest.mark.asyncio
async def test_find_all_paths_sea_rail_drop_valid_on_shipping_date(sqlite_db: Database):
    """Check regressions of bug#131"""
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="DropDateCo")
        point_a = PointFactory(**_unique_point())
        point_mid = PointFactory(**_unique_point())
        point_b = PointFactory(**_unique_point())
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000)
        session.add_all([company, point_a, point_mid, point_b, container])
        await session.flush()

        sea_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_mid.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([sea_route, rail_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        session.add_all([price_sea, price_rail])
        await session.flush()

        drop = DropFactory(
            company_id=company.id,
            container_id=container.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
            effective_from=datetime.date(2024, 6, 1),
            effective_to=datetime.date(2024, 6, 30),
            price=50.0,
        )
        session.add(drop)
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    assert len(routes) >= 1
    route = routes[0]
    assert route.drop is not None
    assert route.drop.price == 50.0


@pytest.mark.asyncio
async def test_find_all_paths_sea_rail_no_drop_filtered_out(sqlite_db: Database):
    """Check regressions of bug#132"""
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="NoDropCo")
        point_a = PointFactory(**_unique_point())
        point_mid = PointFactory(**_unique_point())
        point_b = PointFactory(**_unique_point())
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000)
        session.add_all([company, point_a, point_mid, point_b, container])
        await session.flush()

        sea_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_mid.id,
            dropp_off_point_id=None,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([sea_route, rail_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        session.add_all([price_sea, price_rail])
        await session.commit()

    with patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    sea_rail_routes = [r for r in routes if len(r.segments) == 2]
    assert len(sea_rail_routes) == 0


@pytest.mark.asyncio
async def test_find_all_paths_sea_soc_shown_when_flag_off(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, container = await _seed_basic_data(session)

        drop_point = PointFactory(**_unique_point())
        session.add(drop_point)
        await session.flush()

        sea_soc_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=drop_point.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.SOC,
            is_through=False,
        )
        sea_coc_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=drop_point.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=drop_point.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([sea_soc_route, sea_coc_route, rail_route])
        await session.flush()

        price_sea_soc = PriceFactory(route_id=sea_soc_route.id, container_id=container.id)
        price_sea_coc = PriceFactory(route_id=sea_coc_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        session.add_all([price_sea_soc, price_sea_coc, price_rail])
        await session.flush()

        drop = DropFactory(
            company_id=company.id,
            container_id=container.id,
            start_point_id=drop_point.id,
            end_point_id=point_b.id,
        )
        session.add(drop)
        await session.commit()

    settings = {
        "hide-sea-soc": SettingItem(
            group="feature-flag", name="hide-sea-soc",
            value_type=SettingType.BOOL, value=False,
        ),
        "sea-rail": SettingItem(
            group="feature-flag", name="sea-rail",
            value_type=SettingType.BOOL, value=True,
        ),
    }

    def _mock_setting(group, name, *, session=None):
        return settings.get(name)

    with (
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_mock_setting),
    ):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    sea_rail_routes = [r for r in routes if len(r.segments) == 2]
    assert len(sea_rail_routes) == 2
    sea_owners = {r.segments[0].container_owner for r in sea_rail_routes}
    assert sea_owners == {"SOC", "COC"}


@pytest.mark.asyncio
async def test_find_all_paths_sea_soc_default_when_setting_missing(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, container = await _seed_basic_data(session)

        drop_point = PointFactory(**_unique_point())
        session.add(drop_point)
        await session.flush()

        sea_soc_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=drop_point.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.SOC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=drop_point.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([sea_soc_route, rail_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_soc_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        session.add_all([price_sea, price_rail])
        await session.flush()

        drop = DropFactory(
            company_id=company.id,
            container_id=container.id,
            start_point_id=drop_point.id,
            end_point_id=point_b.id,
        )
        session.add(drop)
        await session.commit()

    with (
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", return_value=None),
    ):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    sea_rail_routes = [r for r in routes if len(r.segments) == 2]
    assert len(sea_rail_routes) == 1
    assert sea_rail_routes[0].segments[0].container_owner == "SOC"


@pytest.mark.asyncio
async def test_find_all_paths_sea_soc_hidden_by_flag(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, container = await _seed_basic_data(session)

        drop_point = PointFactory(**_unique_point())
        session.add(drop_point)
        await session.flush()

        sea_soc_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=drop_point.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.SOC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=drop_point.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.SOC,
            is_through=False,
        )
        session.add_all([sea_soc_route, rail_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_soc_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        session.add_all([price_sea, price_rail])
        await session.flush()

        drop = DropFactory(
            company_id=company.id,
            container_id=container.id,
            start_point_id=drop_point.id,
            end_point_id=point_b.id,
        )
        session.add(drop)
        await session.commit()

    settings = {
        "hide-sea-soc": SettingItem(
            group="feature-flag", name="hide-sea-soc",
            value_type=SettingType.BOOL, value=True,
        ),
        "sea-rail": SettingItem(
            group="feature-flag", name="sea-rail",
            value_type=SettingType.BOOL, value=True,
        ),
    }

    def _mock_setting(group, name, *, session=None):
        return settings.get(name)

    with (
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_mock_setting),
    ):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            container_ids=[container.id],
        )

    routes = list(result)
    sea_rail_routes = [r for r in routes if len(r.segments) == 2]
    assert len(sea_rail_routes) == 0


@pytest.mark.asyncio
async def test_find_all_paths_head_truck_rail_direct(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="TruckCo")
        truck_company = CompanyFactory(name="TruckOnly")
        point_door = PointFactory(**_unique_point())
        point_port = PointFactory(**_unique_point())
        point_dest = PointFactory(**_unique_point())
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type="DC")
        session.add_all([company, truck_company, point_door, point_port, point_dest, container])
        await session.flush()

        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_port.id,
            end_point_id=point_dest.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        truck_route = RouteFactory(
            company_id=truck_company.id,
            start_point_id=point_door.id,
            end_point_id=point_port.id,
            type=RouteType.TRUCK,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([rail_route, truck_route])
        await session.flush()

        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        price_truck = PriceFactory(route_id=truck_route.id, container_id=container.id)
        session.add_all([price_rail, price_truck])
        await session.commit()

    settings = {
        "rail-direct": SettingItem(
            group="feature-flag", name="rail-direct",
            value_type=SettingType.BOOL, value=True,
        ),
        "head-truck": SettingItem(
            group="feature-flag", name="head-truck",
            value_type=SettingType.BOOL, value=True,
        ),
    }

    def _mock_setting(group, name, *, session=None):
        return settings.get(name)

    with (
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_mock_setting),
    ):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_door.id,
            end_point_id=point_dest.id,
            container_ids=[container.id],
            head_truck=True,
        )

    routes = list(result)
    truck_routes = [r for r in routes if any(s.type == "TRUCK" for s in r.segments)]
    assert len(truck_routes) >= 1
    route = truck_routes[0]
    types = [s.type for s in route.segments]
    assert types == ["TRUCK", "RAIL"]


@pytest.mark.asyncio
async def test_find_all_paths_head_truck_sea_direct(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="SeaCo")
        truck_company = CompanyFactory(name="TruckCo")
        point_door = PointFactory(**_unique_point())
        point_port = PointFactory(**_unique_point())
        point_dest = PointFactory(**_unique_point())
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type="DC")
        session.add_all([company, truck_company, point_door, point_port, point_dest, container])
        await session.flush()

        sea_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_port.id,
            end_point_id=point_dest.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        truck_route = RouteFactory(
            company_id=truck_company.id,
            start_point_id=point_door.id,
            end_point_id=point_port.id,
            type=RouteType.TRUCK,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([sea_route, truck_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_route.id, container_id=container.id)
        price_truck = PriceFactory(route_id=truck_route.id, container_id=container.id)
        session.add_all([price_sea, price_truck])
        await session.commit()

    settings = {
        "sea-direct": SettingItem(
            group="feature-flag", name="sea-direct",
            value_type=SettingType.BOOL, value=True,
        ),
        "head-truck": SettingItem(
            group="feature-flag", name="head-truck",
            value_type=SettingType.BOOL, value=True,
        ),
    }

    def _mock_setting(group, name, *, session=None):
        return settings.get(name)

    with (
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_mock_setting),
    ):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_door.id,
            end_point_id=point_dest.id,
            container_ids=[container.id],
            head_truck=True,
        )

    routes = list(result)
    truck_routes = [r for r in routes if any(s.type == "TRUCK" for s in r.segments)]
    assert len(truck_routes) >= 1
    route = truck_routes[0]
    types = [s.type for s in route.segments]
    assert types == ["TRUCK", "SEA"]


@pytest.mark.asyncio
async def test_find_all_paths_tail_truck_rail_direct(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="RailCo")
        truck_company = CompanyFactory(name="TruckCo")
        point_origin = PointFactory(**_unique_point())
        point_port = PointFactory(**_unique_point())
        point_door = PointFactory(**_unique_point())
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type="DC")
        session.add_all([company, truck_company, point_origin, point_port, point_door, container])
        await session.flush()

        rail_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_origin.id,
            end_point_id=point_port.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        truck_route = RouteFactory(
            company_id=truck_company.id,
            start_point_id=point_port.id,
            end_point_id=point_door.id,
            type=RouteType.TRUCK,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([rail_route, truck_route])
        await session.flush()

        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        price_truck = PriceFactory(route_id=truck_route.id, container_id=container.id)
        session.add_all([price_rail, price_truck])
        await session.commit()

    settings = {
        "rail-direct": SettingItem(
            group="feature-flag", name="rail-direct",
            value_type=SettingType.BOOL, value=True,
        ),
        "tail-truck": SettingItem(
            group="feature-flag", name="tail-truck",
            value_type=SettingType.BOOL, value=True,
        ),
    }

    def _mock_setting(group, name, *, session=None):
        return settings.get(name)

    with (
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_mock_setting),
    ):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_origin.id,
            end_point_id=point_door.id,
            container_ids=[container.id],
            tail_truck=True,
        )

    routes = list(result)
    truck_routes = [r for r in routes if any(s.type == "TRUCK" for s in r.segments)]
    assert len(truck_routes) >= 1
    route = truck_routes[0]
    types = [s.type for s in route.segments]
    assert types == ["RAIL", "TRUCK"]


@pytest.mark.asyncio
async def test_find_all_paths_tail_truck_sea_direct(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="SeaCo")
        truck_company = CompanyFactory(name="TruckCo")
        point_origin = PointFactory(**_unique_point())
        point_port = PointFactory(**_unique_point())
        point_door = PointFactory(**_unique_point())
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type="DC")
        session.add_all([company, truck_company, point_origin, point_port, point_door, container])
        await session.flush()

        sea_route = RouteFactory(
            company_id=company.id,
            start_point_id=point_origin.id,
            end_point_id=point_port.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        truck_route = RouteFactory(
            company_id=truck_company.id,
            start_point_id=point_port.id,
            end_point_id=point_door.id,
            type=RouteType.TRUCK,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([sea_route, truck_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_route.id, container_id=container.id)
        price_truck = PriceFactory(route_id=truck_route.id, container_id=container.id)
        session.add_all([price_sea, price_truck])
        await session.commit()

    settings = {
        "sea-direct": SettingItem(
            group="feature-flag", name="sea-direct",
            value_type=SettingType.BOOL, value=True,
        ),
        "tail-truck": SettingItem(
            group="feature-flag", name="tail-truck",
            value_type=SettingType.BOOL, value=True,
        ),
    }

    def _mock_setting(group, name, *, session=None):
        return settings.get(name)

    with (
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_mock_setting),
    ):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_origin.id,
            end_point_id=point_door.id,
            container_ids=[container.id],
            tail_truck=True,
        )

    routes = list(result)
    truck_routes = [r for r in routes if any(s.type == "TRUCK" for s in r.segments)]
    assert len(truck_routes) >= 1
    route = truck_routes[0]
    types = [s.type for s in route.segments]
    assert types == ["SEA", "TRUCK"]


@pytest.mark.asyncio
async def test_find_all_paths_head_truck_sea_rail(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        sea_co = CompanyFactory(name="SeaCo")
        truck_co = CompanyFactory(name="TruckCo")
        point_door = PointFactory(**_unique_point())
        point_sea_start = PointFactory(**_unique_point())
        point_drop = PointFactory(**_unique_point())
        point_dest = PointFactory(**_unique_point())
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type="DC")
        session.add_all([sea_co, truck_co, point_door, point_sea_start, point_drop, point_dest, container])
        await session.flush()

        truck_route = RouteFactory(
            company_id=truck_co.id,
            start_point_id=point_door.id,
            end_point_id=point_sea_start.id,
            type=RouteType.TRUCK,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        sea_route = RouteFactory(
            company_id=sea_co.id,
            start_point_id=point_sea_start.id,
            end_point_id=point_drop.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=sea_co.id,
            start_point_id=point_drop.id,
            end_point_id=point_dest.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([truck_route, sea_route, rail_route])
        await session.flush()

        price_truck = PriceFactory(route_id=truck_route.id, container_id=container.id)
        price_sea = PriceFactory(route_id=sea_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        session.add_all([price_truck, price_sea, price_rail])
        await session.flush()

        drop = DropFactory(
            company_id=sea_co.id,
            container_id=container.id,
            start_point_id=point_drop.id,
            end_point_id=point_dest.id,
        )
        session.add(drop)
        await session.commit()

    settings = {
        "sea-rail": SettingItem(
            group="feature-flag", name="sea-rail",
            value_type=SettingType.BOOL, value=True,
        ),
        "head-truck": SettingItem(
            group="feature-flag", name="head-truck",
            value_type=SettingType.BOOL, value=True,
        ),
    }

    def _mock_setting(group, name, *, session=None):
        return settings.get(name)

    with (
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_mock_setting),
    ):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_door.id,
            end_point_id=point_dest.id,
            container_ids=[container.id],
            head_truck=True,
        )

    routes = list(result)
    truck_routes = [r for r in routes if any(s.type == "TRUCK" for s in r.segments)]
    assert len(truck_routes) >= 1
    route = truck_routes[0]
    types = [s.type for s in route.segments]
    assert types == ["TRUCK", "SEA", "RAIL"]


@pytest.mark.asyncio
async def test_find_all_paths_tail_truck_sea_rail(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        sea_co = CompanyFactory(name="SeaCo")
        truck_co = CompanyFactory(name="TruckCo")
        point_origin = PointFactory(**_unique_point())
        point_drop = PointFactory(**_unique_point())
        point_rail_end = PointFactory(**_unique_point())
        point_door = PointFactory(**_unique_point())
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type="DC")
        session.add_all([sea_co, truck_co, point_origin, point_drop, point_rail_end, point_door, container])
        await session.flush()

        sea_route = RouteFactory(
            company_id=sea_co.id,
            start_point_id=point_origin.id,
            end_point_id=point_drop.id,
            type=RouteType.SEA,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        rail_route = RouteFactory(
            company_id=sea_co.id,
            start_point_id=point_drop.id,
            end_point_id=point_rail_end.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        truck_route = RouteFactory(
            company_id=truck_co.id,
            start_point_id=point_rail_end.id,
            end_point_id=point_door.id,
            type=RouteType.TRUCK,
            container_owner=ContainerOwner.COC,
            is_through=False,
        )
        session.add_all([sea_route, rail_route, truck_route])
        await session.flush()

        price_sea = PriceFactory(route_id=sea_route.id, container_id=container.id)
        price_rail = PriceFactory(route_id=rail_route.id, container_id=container.id)
        price_truck = PriceFactory(route_id=truck_route.id, container_id=container.id)
        session.add_all([price_sea, price_rail, price_truck])
        await session.flush()

        drop = DropFactory(
            company_id=sea_co.id,
            container_id=container.id,
            start_point_id=point_drop.id,
            end_point_id=point_rail_end.id,
        )
        session.add(drop)
        await session.commit()

    settings = {
        "sea-rail": SettingItem(
            group="feature-flag", name="sea-rail",
            value_type=SettingType.BOOL, value=True,
        ),
        "tail-truck": SettingItem(
            group="feature-flag", name="tail-truck",
            value_type=SettingType.BOOL, value=True,
        ),
    }

    def _mock_setting(group, name, *, session=None):
        return settings.get(name)

    with (
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_mock_setting),
    ):
        result = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=point_origin.id,
            end_point_id=point_door.id,
            container_ids=[container.id],
            tail_truck=True,
        )

    routes = list(result)
    truck_routes = [r for r in routes if any(s.type == "TRUCK" for s in r.segments)]
    assert len(truck_routes) >= 1
    route = truck_routes[0]
    types = [s.type for s in route.segments]
    assert types == ["SEA", "RAIL", "TRUCK"]
