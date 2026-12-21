from services.crud.route_segments import crud_route_segments
from shared.orm.route import PriceModel, RouteModel, ServicePriceModel
from sqlalchemy import func, select

from ...factories import (
    CompanyFactory,
    ContainerFactory,
    PointFactory,
    PriceFactory,
    RouteFactory,
    ServiceFactory,
    ServicePriceFactory,
)


async def test_delete_route_segment_removes_prices_and_services(sqlite_session) -> None:
    company = CompanyFactory()
    start_point = PointFactory(city="Alpha")
    end_point = PointFactory(city="Beta", RU_city="Бета")
    container = ContainerFactory()
    service = ServiceFactory()
    route = RouteFactory(company=company, start_point=start_point, end_point=end_point)
    price = PriceFactory(route=route, container=container)
    service_price = ServicePriceFactory(route=route, service=service, container=container)
    sqlite_session.add_all([company, start_point, end_point, container, service, route, price, service_price])
    await sqlite_session.commit()

    await crud_route_segments.delete(sqlite_session, route.id)
    await sqlite_session.commit()

    for model in (RouteModel, PriceModel, ServicePriceModel):
        count = (await sqlite_session.execute(select(func.count()).select_from(model))).scalar()
        assert count == 0
