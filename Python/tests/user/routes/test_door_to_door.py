import datetime
from unittest.mock import patch

import pytest
from entrypoints.user.schemas.form_requests import CalculateFormRequest
from services.routes.calculation import calculate_routes
from shared.database import Database
from shared.orm.container import ContainerType
from shared.orm.route import ContainerOwner, RouteType

from ...factories import (
    CompanyFactory,
    ContainerFactory,
    PointFactory,
    PriceFactory,
    RouteFactory,
)


def _route(company_id, start_id, end_id, route_type):
    return RouteFactory(
        company_id=company_id,
        start_point_id=start_id,
        end_point_id=end_id,
        type=route_type,
        container_owner=ContainerOwner.COC,
    )


@pytest.mark.asyncio
async def test_door_option_returns_direct_and_via_truck_routes(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company = CompanyFactory(name="DoorCo")
        origin = PointFactory(city="DoorOrigin", RU_city="Старт", country="TA", RU_country="TA")
        port = PointFactory(city="DoorPort", RU_city="Порт", country="TB", RU_country="TB")
        city = PointFactory(city="DoorCity", RU_city="Город", country="TC", RU_country="TC")
        container = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type=ContainerType.DC)
        session.add_all([company, origin, port, city, container])
        await session.flush()

        direct = _route(company.id, origin.id, city.id, RouteType.RAIL)
        to_port = _route(company.id, origin.id, port.id, RouteType.RAIL)
        truck = _route(company.id, port.id, city.id, RouteType.TRUCK)
        session.add_all([direct, to_port, truck])
        await session.flush()
        session.add_all([
            PriceFactory(route_id=direct.id, container_id=container.id),
            PriceFactory(route_id=to_port.id, container_id=container.id),
            PriceFactory(route_id=truck.id, container_id=container.id),
        ])
        await session.commit()
        ids = (origin.id, city.id)

    def _no_settings(group, name, *, session=None):
        return None

    def _request(tail_truck: bool) -> CalculateFormRequest:
        return CalculateFormRequest(
            dispatchDate=datetime.date(2024, 6, 15),
            departureInternalIds=[ids[0]],
            destinationInternalIds=[ids[1]],
            departureExternalIds=[],
            destinationExternalIds=[],
            cargoWeight=20000,
            containerType="20DC",
            tailTruck=tail_truck,
        )

    with (
        patch("data.internal.aggregators.containers.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_no_settings),
    ):
        with_door, errors = await calculate_routes(_request(tail_truck=True))
        without_door, _ = await calculate_routes(_request(tail_truck=False))

    assert errors == []
    shapes = {tuple(segment.type for segment in route.segments) for route in with_door}
    assert shapes == {("RAIL",), ("RAIL", "TRUCK")}
    assert [tuple(segment.type for segment in route.segments) for route in without_door] == [("RAIL",)]
