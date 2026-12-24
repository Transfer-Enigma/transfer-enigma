import datetime

from fastapi import HTTPException

import pytest
from entrypoints.admin.schemas.data_browser import RentalRateCreate
from services.crud.rental_rates import crud_rental_rates
from shared.database import Database
from shared.orm.container import ContainerType

from ...factories import CompanyFactory, ContainerFactory, PointFactory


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
