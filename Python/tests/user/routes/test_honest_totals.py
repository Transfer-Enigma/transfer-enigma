import datetime
from unittest.mock import patch

import pytest
from data.internal.aggregators.routes import find_all_paths
from shared.database import Database
from shared.orm.container import ContainerType
from shared.orm.point import PointModel
from shared.orm.route import ContainerOwner, RouteType

from ...factories import (
    CompanyFactory,
    ContainerFactory,
    DropFactory,
    PointFactory,
    PriceFactory,
    RouteFactory,
)


def _point(city: str, ru_city: str) -> PointModel:
    return PointFactory(city=city, country="TC", RU_city=ru_city, RU_country="ТестСтрана")


def _no_settings(group, name, *, session=None):
    return None


@pytest.mark.asyncio
async def test_route_priced_only_for_other_container_returns_without_base_price(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="HonestCo")
        point_a = _point("AlphaCity", "Альфа")
        point_b = _point("BetaCity", "Бета")
        container_20 = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type=ContainerType.DC)
        container_40 = ContainerFactory(size=40, weight_from=0, weight_to=28000, name="40HC", type=ContainerType.HC)
        session.add_all([company, point_a, point_b, container_20, container_40])
        await session.flush()

        unpriced = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
        )
        priced = RouteFactory(
            company_id=company.id,
            start_point_id=point_b.id,
            end_point_id=point_a.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
        )
        session.add_all([unpriced, priced])
        await session.flush()
        session.add_all([
            PriceFactory(route_id=unpriced.id, container_id=container_40.id),
            PriceFactory(route_id=priced.id, container_id=container_20.id),
        ])
        await session.commit()
        ids = (point_a.id, point_b.id, container_20.id, unpriced.id, priced.id)

    with (
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_no_settings),
    ):
        forward = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=ids[0],
            end_point_id=ids[1],
            container_ids=[ids[2]],
        )
        backward = await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=ids[1],
            end_point_id=ids[0],
            container_ids=[ids[2]],
        )

    (unpriced_result,) = (r for r in forward if r.segments[0].id == ids[3])
    assert unpriced_result.segments[0].prices == []

    (priced_result,) = (r for r in backward if r.segments[0].id == ids[4])
    assert len(priced_result.segments[0].prices) == 1


async def _seed_sea_rail(sqlite_db: Database, *, sea_priced: bool, rail_priced: bool) -> tuple[int, ...]:
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="HonestSeaRailCo")
        point_a = _point("AlphaCity", "Альфа")
        point_mid = _point("MidCity", "Мид")
        point_b = _point("BetaCity", "Бета")
        container_20 = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type=ContainerType.DC)
        container_40 = ContainerFactory(size=40, weight_from=0, weight_to=28000, name="40HC", type=ContainerType.HC)
        session.add_all([company, point_a, point_mid, point_b, container_20, container_40])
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
        session.add_all([
            PriceFactory(
                route_id=sea_route.id,
                container_id=(container_20 if sea_priced else container_40).id,
                value=1000.0,
            ),
            PriceFactory(
                route_id=rail_route.id,
                container_id=(container_20 if rail_priced else container_40).id,
                value=700.0,
            ),
        ])
        await session.flush()
        session.add(DropFactory(
            company_id=company.id,
            container_id=container_20.id,
            start_point_id=point_mid.id,
            end_point_id=point_b.id,
            price=999.0,
        ))
        await session.commit()
        return (point_a.id, point_b.id, container_20.id)


async def _find_sea_rail(sqlite_db: Database, ids: tuple[int, ...]):
    with (
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_no_settings),
    ):
        return await find_all_paths(
            date=datetime.date(2024, 6, 15),
            start_point_id=ids[0],
            end_point_id=ids[1],
            container_ids=[ids[2]],
        )


@pytest.mark.asyncio
async def test_sea_rail_without_sea_base_price_keeps_rail_prices_and_drop(sqlite_db: Database):
    ids = await _seed_sea_rail(sqlite_db, sea_priced=False, rail_priced=True)

    routes = await _find_sea_rail(sqlite_db, ids)

    assert len(routes) == 1
    route = routes[0]
    assert len(route.segments) == 2
    assert route.segments[0].type == "SEA"
    assert route.segments[0].prices == []
    assert route.segments[1].type == "RAIL"
    assert len(route.segments[1].prices) == 1
    assert route.segments[1].prices[0].value == 700.0
    assert route.drop is not None
    assert route.drop.price == 999.0


@pytest.mark.asyncio
async def test_sea_rail_without_any_base_price_keeps_drop(sqlite_db: Database):
    ids = await _seed_sea_rail(sqlite_db, sea_priced=False, rail_priced=False)

    routes = await _find_sea_rail(sqlite_db, ids)

    assert len(routes) == 1
    route = routes[0]
    assert len(route.segments) == 2
    assert route.segments[0].prices == []
    assert route.segments[1].prices == []
    assert route.drop is not None
    assert route.drop.price == 999.0
