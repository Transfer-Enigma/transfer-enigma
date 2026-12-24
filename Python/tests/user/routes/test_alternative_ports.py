from fastapi import HTTPException

import pytest
from entrypoints.admin.schemas.data_browser import AlternativePortCreate
from services.crud.alternative_ports import crud_alternative_ports
from shared.database import Database
from shared.orm.container import ContainerType

from ...factories import CompanyFactory, ContainerFactory, PointFactory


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
