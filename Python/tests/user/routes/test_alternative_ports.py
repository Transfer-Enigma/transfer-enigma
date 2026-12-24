import datetime
from unittest.mock import patch

from fastapi import HTTPException

import pytest
from entrypoints.admin.schemas.data_browser import AlternativePortCreate
from entrypoints.user.schemas.form_requests import CalculateFormRequest
from services.crud.alternative_ports import crud_alternative_ports
from services.routes.calculation import calculate_routes
from shared.database import Database
from shared.orm.alternative_port import AlternativePortModel
from shared.orm.container import ContainerType
from shared.orm.route import ContainerOwner, RouteType

from ...factories import (
    CompanyFactory,
    ContainerFactory,
    PointFactory,
    PriceFactory,
    RouteFactory,
)


async def _seed_points(session):
    company = CompanyFactory(name="AltCo")
    point_a = PointFactory(city="AltOrigin", RU_city="Старт", country="TA", RU_country="TA")
    point_b = PointFactory(city="AltRequested", RU_city="Назначение", country="TB", RU_country="TB")
    point_c = PointFactory(city="AltNeighbour", RU_city="Сосед", country="TC", RU_country="TC")
    container = ContainerFactory(size=20, weight_from=0, weight_to=28000, name="20DC", type=ContainerType.DC)
    session.add_all([company, point_a, point_b, point_c, container])
    await session.flush()
    return company, point_a, point_b, point_c, container


@pytest.mark.asyncio
async def test_crud_creates_link_and_rejects_duplicates(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        _, point_a, point_b, point_c, _ = await _seed_points(session)
        await session.commit()

        created = await crud_alternative_ports.create(
            session, AlternativePortCreate(point_id=point_b.id, alternative_point_id=point_c.id)
        )
        assert created.point_id == point_b.id
        assert created.alternative_point_id == point_c.id

        with pytest.raises(HTTPException) as duplicate:
            await crud_alternative_ports.create(
                session, AlternativePortCreate(point_id=point_b.id, alternative_point_id=point_c.id)
            )
        assert duplicate.value.status_code == 409

        with pytest.raises(HTTPException) as self_pair:
            await crud_alternative_ports.create(
                session, AlternativePortCreate(point_id=point_a.id, alternative_point_id=point_a.id)
            )
        assert self_pair.value.status_code == 422

        with pytest.raises(HTTPException) as missing:
            await crud_alternative_ports.create(
                session, AlternativePortCreate(point_id=point_b.id, alternative_point_id=999999)
            )
        assert missing.value.status_code == 422


@pytest.mark.asyncio
async def test_calculation_includes_alternative_port_routes(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, point_c, container = await _seed_points(session)
        direct = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_b.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
        )
        via_alternative = RouteFactory(
            company_id=company.id,
            start_point_id=point_a.id,
            end_point_id=point_c.id,
            type=RouteType.RAIL,
            container_owner=ContainerOwner.COC,
        )
        session.add_all([
            direct,
            via_alternative,
            AlternativePortModel(point_id=point_b.id, alternative_point_id=point_c.id),
        ])
        await session.flush()
        session.add_all([
            PriceFactory(route_id=direct.id, container_id=container.id),
            PriceFactory(route_id=via_alternative.id, container_id=container.id),
        ])
        await session.commit()
        ids = (point_a.id, point_b.id)

    def _no_settings(group, name, *, session=None):
        return None

    request = CalculateFormRequest(
        dispatchDate=datetime.date(2024, 6, 15),
        departureInternalIds=[ids[0]],
        destinationInternalIds=[ids[1]],
        departureExternalIds=[],
        destinationExternalIds=[],
        cargoWeight=20000,
        containerType="20DC",
        viaAlternativePorts=True,
    )

    with (
        patch("data.internal.aggregators.containers.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_database", return_value=sqlite_db),
        patch("data.internal.aggregators.routes.get_setting_cached", side_effect=_no_settings),
        patch("services.routes.alternatives.get_database", return_value=sqlite_db),
    ):
        routes, errors = await calculate_routes(request)

    assert errors == []
    by_flag = {route.segments[-1].arrived_via_alternative_port: route for route in routes}
    assert set(by_flag) == {False, True}
    assert by_flag[False].segments[-1].endPointName == "Назначение"
    assert by_flag[True].segments[-1].endPointName == "Сосед"
