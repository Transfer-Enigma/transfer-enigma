import datetime
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from services.routes.analogues import apply_service_estimates
from services.routes_loading.detail.uploader import create_route_service
from shared.database import Database
from shared.models.route_entities import RouteResult, RouteSegment, ServiceItem
from shared.orm.container import ContainerType
from shared.orm.route import ContainerOwner, RouteType

from ...factories import (
    CompanyFactory,
    ContainerFactory,
    PointFactory,
    RouteFactory,
    ServiceFactory,
    ServicePriceFactory,
)

DATE = datetime.date(2024, 6, 15)


async def _seed(session):
    company = CompanyFactory(name="AnalogCo")
    point_a = PointFactory(city="AnalogA", RU_city="Альфа", country="TA", RU_country="TA")
    point_b = PointFactory(city="AnalogB", RU_city="Бета", country="TB", RU_country="TB")
    point_c = PointFactory(city="AnalogC", RU_city="Гамма", country="TC", RU_country="TC")
    container = ContainerFactory(size=20, weight_from=0, weight_to=24, name="20DC≤24t", type=ContainerType.DC)
    service = ServiceFactory(name="Guard", internal_name="guard")
    session.add_all([company, point_a, point_b, point_c, container, service])
    await session.flush()
    return company, point_a, point_b, point_c, container, service


def _route(company_id, start_id, end_id, effective_from=None, effective_to=None):
    return RouteFactory(
        company_id=company_id,
        start_point_id=start_id,
        end_point_id=end_id,
        type=RouteType.RAIL,
        container_owner=ContainerOwner.COC,
        effective_from=effective_from or datetime.date(2024, 1, 1),
        effective_to=effective_to or datetime.date(2024, 12, 31),
    )


async def _add_service_price(session, route, service, price, currency="RUB", container_id=None, vat_included=None):
    row = ServicePriceFactory(route_id=route.id, service_id=service.id, container_id=container_id)
    row.price = price
    row.currency = currency
    row.vat_included = vat_included
    session.add(row)
    await session.flush()
    return row


def _target(route_id, service_id, **overrides) -> RouteResult:
    segment = RouteSegment(
        id=route_id,
        company="AnalogCo",
        type="RAIL",
        effectiveFrom=datetime.date(2024, 1, 1),
        effectiveTo=datetime.date(2024, 12, 31),
        startPointCountry="TA",
        startPointName="Альфа",
        endPointCountry="TB",
        endPointName="Бета",
    )
    service = ServiceItem(
        segment_id=route_id,
        service_id=service_id,
        name="Guard",
        description="",
        **overrides,
    )
    return RouteResult(segments=[segment], services=[service])


async def _run(sqlite_db, routes):
    with patch("services.routes.analogues.get_database", return_value=sqlite_db):
        await apply_service_estimates(routes, DATE)
    return routes[0].services[0]


@pytest.mark.asyncio
async def test_unknown_service_filled_from_same_leg_source(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, point_c, container, service = await _seed(session)
        target_route = _route(company.id, point_a.id, point_b.id)
        source_route = _route(company.id, point_a.id, point_b.id, effective_from=datetime.date(2024, 3, 1))
        other_leg = _route(company.id, point_a.id, point_c.id)
        session.add_all([target_route, source_route, other_leg])
        await session.flush()
        await _add_service_price(session, target_route, service, None, currency=None)
        await _add_service_price(session, source_route, service, 500.0)
        await _add_service_price(session, other_leg, service, 999.0)
        await session.commit()
        ids = (target_route.id, source_route.id, service.id)

    result = _target(ids[0], ids[2])
    filled = await _run(sqlite_db, [result])

    assert filled.price == 500.0
    assert filled.currency == "RUB"
    assert filled.estimated is True
    assert filled.estimate_source_segment_id == ids[1]
    assert filled.estimate_source_label is not None
    assert "AnalogCo" in filled.estimate_source_label


@pytest.mark.asyncio
async def test_confirmed_price_is_never_overwritten(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, point_c, container, service = await _seed(session)
        target_route = _route(company.id, point_a.id, point_b.id)
        source_route = _route(company.id, point_a.id, point_b.id)
        session.add_all([target_route, source_route])
        await session.flush()
        await _add_service_price(session, target_route, service, 100.0)
        await _add_service_price(session, source_route, service, 500.0)
        await session.commit()
        ids = (target_route.id, service.id)

    result = _target(ids[0], ids[1], price=100.0, currency="RUB")
    filled = await _run(sqlite_db, [result])

    assert filled.price == 100.0
    assert filled.estimated is False


@pytest.mark.asyncio
async def test_currency_mismatch_blocks_estimate(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, point_c, container, service = await _seed(session)
        target_route = _route(company.id, point_a.id, point_b.id)
        source_route = _route(company.id, point_a.id, point_b.id)
        session.add_all([target_route, source_route])
        await session.flush()
        await _add_service_price(session, source_route, service, 500.0, currency="RUB")
        await session.commit()
        ids = (target_route.id, service.id)

    result = _target(ids[0], ids[1], currency="USD")
    filled = await _run(sqlite_db, [result])

    assert filled.price is None
    assert filled.estimated is False


@pytest.mark.asyncio
async def test_container_must_match_exactly(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, point_c, container, service = await _seed(session)
        target_route = _route(company.id, point_a.id, point_b.id)
        general_source = _route(company.id, point_a.id, point_b.id)
        container_source = _route(company.id, point_a.id, point_b.id, effective_from=datetime.date(2024, 2, 1))
        session.add_all([target_route, general_source, container_source])
        await session.flush()
        await _add_service_price(session, general_source, service, 500.0)
        await _add_service_price(session, container_source, service, 700.0, container_id=container.id)
        await session.commit()
        ids = (target_route.id, container_source.id, service.id, container.id)

    result = _target(ids[0], ids[2], container_id=ids[3])
    filled = await _run(sqlite_db, [result])

    assert filled.price == 700.0
    assert filled.estimate_source_segment_id == ids[1]


@pytest.mark.asyncio
async def test_vat_mismatch_and_stale_period_block_estimate(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, point_c, container, service = await _seed(session)
        target_route = _route(company.id, point_a.id, point_b.id)
        vat_source = _route(company.id, point_a.id, point_b.id)
        stale_source = _route(
            company.id, point_a.id, point_b.id,
            effective_from=datetime.date(2023, 1, 1), effective_to=datetime.date(2023, 12, 31),
        )
        session.add_all([target_route, vat_source, stale_source])
        await session.flush()
        await _add_service_price(session, vat_source, service, 500.0, vat_included=True)
        await _add_service_price(session, stale_source, service, 300.0)
        await session.commit()
        ids = (target_route.id, service.id)

    result = _target(ids[0], ids[1], vat_included=False)
    filled = await _run(sqlite_db, [result])

    assert filled.price is None
    assert filled.estimated is False


@pytest.mark.asyncio
async def test_freshest_source_wins(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, point_a, point_b, point_c, container, service = await _seed(session)
        target_route = _route(company.id, point_a.id, point_b.id)
        older = _route(company.id, point_a.id, point_b.id, effective_from=datetime.date(2024, 1, 1))
        fresher = _route(company.id, point_a.id, point_b.id, effective_from=datetime.date(2024, 3, 1))
        session.add_all([target_route, older, fresher])
        await session.flush()
        await _add_service_price(session, older, service, 400.0)
        await _add_service_price(session, fresher, service, 600.0)
        await session.commit()
        ids = (target_route.id, fresher.id, service.id)

    result = _target(ids[0], ids[2])
    filled = await _run(sqlite_db, [result])

    assert filled.price == 600.0
    assert filled.estimate_source_segment_id == ids[1]


def test_loader_parses_vat_flag():
    fields_config = SimpleNamespace(
        docs="docs_price", docs_currency="docs_currency", docs_vat="docs_vat",
    )
    services = {"docs_price": ServiceFactory()}
    row = {"docs_price": 100, "docs_currency": "RUB", "docs_vat": "1"}

    service_price = create_route_service(RouteFactory(), services, None, "docs", row, fields_config)

    assert service_price is not None
    assert service_price.vat_included is True
