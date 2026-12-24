import datetime
from unittest.mock import patch

from fastapi import HTTPException

import pytest
from entrypoints.admin.schemas.data_browser import RentalRateCreate
from services.crud.rental_rates import crud_rental_rates
from services.routes.rental import _match_rate, apply_soc_rental
from shared.database import Database
from shared.models.route_entities import RouteResult, RouteSegment
from shared.orm.container import ContainerType
from shared.orm.rental import RentalRateModel
from shared.orm.route import ContainerOwner, RouteType

from ...factories import CompanyFactory, ContainerFactory, PointFactory, RouteFactory

DATE = datetime.date(2024, 6, 15)


async def _seed(session):
    company = CompanyFactory(name="RentalCo")
    pickup = PointFactory(city="RentalPort", RU_city="Порт", country="TA", RU_country="TA")
    middle = PointFactory(city="RentalMid", RU_city="Середина", country="TB", RU_country="TB")
    return_point = PointFactory(city="RentalReturn", RU_city="Возврат", country="TC", RU_country="TC")
    other = PointFactory(city="RentalOther", RU_city="Другой", country="TD", RU_country="TD")
    container = ContainerFactory(size=20, weight_from=0, weight_to=24, name="20DC≤24t", type=ContainerType.DC)
    session.add_all([company, pickup, middle, return_point, other, container])
    await session.flush()
    return company, pickup, middle, return_point, other, container


def _db_route(company_id, start_id, end_id, route_type, dropp_off_point_id=None):
    return RouteFactory(
        company_id=company_id,
        start_point_id=start_id,
        end_point_id=end_id,
        dropp_off_point_id=dropp_off_point_id,
        type=route_type,
        container_owner=ContainerOwner.COC,
    )


def _segment(segment_id, segment_type, start_name, end_name, start_country="TA", end_country="TC"):
    return RouteSegment(
        id=segment_id,
        company="RentalCo",
        type=segment_type,
        effectiveFrom=datetime.date(2024, 1, 1),
        effectiveTo=datetime.date(2024, 12, 31),
        startPointCountry=start_country,
        startPointName=start_name,
        endPointCountry=end_country,
        endPointName=end_name,
    )


async def _apply(sqlite_db, routes, container_id, requested_pickup_id=None, usage_days=None):
    with patch("services.routes.rental.get_database", return_value=sqlite_db):
        await apply_soc_rental(routes, DATE, [container_id], requested_pickup_id, usage_days)
    return routes[0]


@pytest.mark.asyncio
async def test_sea_route_gets_rental_with_default_three_percent_and_overage(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, pickup, middle, return_point, other, container = await _seed(session)
        sea = _db_route(company.id, pickup.id, return_point.id, RouteType.SEA)
        session.add(sea)
        await session.flush()
        session.add(RentalRateModel(
            pickup_point_id=pickup.id, return_point_id=return_point.id, container_id=container.id,
            price=1000.0, currency="USD", conversation_percents=None,
            deposit_value=500.0, deposit_currency="USD",
            free_days=10, daily_rate=100.0, daily_currency="USD",
            effective_from=datetime.date(2024, 1, 1), effective_to=datetime.date(2024, 12, 31),
        ))
        await session.commit()
        ids = (sea.id, container.id, pickup.id)

    route = RouteResult(segments=[_segment(ids[0], "SEA", "Порт", "Возврат")])
    result = await _apply(sqlite_db, [route], ids[1], requested_pickup_id=ids[2], usage_days=15)

    rental, overage = result.services
    assert rental.price == 1000.0
    assert rental.currency == "USD"
    assert rental.conversation_percents == 3.0
    assert rental.rental_default_conversion is True
    assert rental.deposit_value == 500.0
    assert rental.rental_pickup_mismatch is False
    assert overage.price == 500.0


@pytest.mark.asyncio
async def test_missing_rental_leaves_unknown_charge(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, pickup, middle, return_point, other, container = await _seed(session)
        sea = _db_route(company.id, pickup.id, return_point.id, RouteType.SEA)
        session.add(sea)
        await session.commit()
        ids = (sea.id, container.id)

    route = RouteResult(segments=[_segment(ids[0], "SEA", "Порт", "Возврат")])
    result = await _apply(sqlite_db, [route], ids[1])

    (rental,) = result.services
    assert rental.price is None
    assert rental.checked is True


@pytest.mark.asyncio
async def test_domestic_rail_is_not_charged_rental(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, pickup, middle, return_point, other, container = await _seed(session)
        rail = _db_route(company.id, pickup.id, return_point.id, RouteType.RAIL)
        session.add(rail)
        await session.flush()
        session.add(RentalRateModel(
            pickup_point_id=pickup.id, return_point_id=return_point.id, container_id=container.id,
            price=1000.0, currency="USD",
            effective_from=datetime.date(2024, 1, 1), effective_to=datetime.date(2024, 12, 31),
        ))
        await session.commit()
        ids = (rail.id, container.id)

    route = RouteResult(segments=[_segment(ids[0], "RAIL", "Порт", "Возврат", start_country="TA", end_country="TA")])
    result = await _apply(sqlite_db, [route], ids[1])

    assert result.services == []


@pytest.mark.asyncio
async def test_explicit_zero_percents_and_pickup_mismatch(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, pickup, middle, return_point, other, container = await _seed(session)
        sea = _db_route(company.id, pickup.id, return_point.id, RouteType.SEA)
        session.add(sea)
        await session.flush()
        session.add(RentalRateModel(
            pickup_point_id=pickup.id, return_point_id=return_point.id, container_id=container.id,
            price=800.0, currency="RUB", conversation_percents=0.0,
            effective_from=datetime.date(2024, 1, 1), effective_to=datetime.date(2024, 12, 31),
        ))
        await session.commit()
        ids = (sea.id, container.id, other.id)

    route = RouteResult(segments=[_segment(ids[0], "SEA", "Порт", "Возврат")])
    result = await _apply(sqlite_db, [route], ids[1], requested_pickup_id=ids[2])

    (rental,) = result.services
    assert rental.conversation_percents == 0.0
    assert rental.rental_default_conversion is False
    assert rental.rental_pickup_mismatch is True
    assert rental.rental_pickup_name == "Порт"


@pytest.mark.asyncio
async def test_rental_crud_validation(sqlite_db: Database):
    async with sqlite_db.session_context() as session:
        company, pickup, middle, return_point, other, container = await _seed(session)
        await session.commit()

        created = await crud_rental_rates.create(session, RentalRateCreate(
            pickup_point_id=pickup.id, return_point_id=return_point.id, container_id=container.id,
            price=100.0, currency="usd",
            effective_from=datetime.date(2024, 1, 1), effective_to=datetime.date(2024, 12, 31),
        ))
        assert created.currency == "USD"

        with pytest.raises(HTTPException) as bad_dates:
            await crud_rental_rates.create(session, RentalRateCreate(
                pickup_point_id=pickup.id, return_point_id=return_point.id, container_id=container.id,
                effective_from=datetime.date(2025, 1, 1), effective_to=datetime.date(2024, 1, 1),
            ))
        assert bad_dates.value.status_code == 422

        with pytest.raises(HTTPException) as missing_container:
            await crud_rental_rates.create(session, RentalRateCreate(
                pickup_point_id=pickup.id, return_point_id=return_point.id, container_id=999999,
                effective_from=datetime.date(2024, 1, 1), effective_to=datetime.date(2024, 12, 31),
            ))
        assert missing_container.value.status_code == 422


def test_match_rate_prefers_priced_row_over_newer_unpriced():
    from types import SimpleNamespace

    key = (1, 2, 3)
    unpriced_newer = SimpleNamespace(price=None, effective_from=datetime.date(2024, 6, 1))
    priced_older = SimpleNamespace(price=100.0, effective_from=datetime.date(2024, 1, 1))
    rates_by_key = {key: [unpriced_newer, priced_older]}

    assert _match_rate(rates_by_key, 1, 2, [3]) is priced_older
