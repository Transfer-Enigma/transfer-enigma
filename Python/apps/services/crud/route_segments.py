from dataclasses import dataclass

from services.crud.base import CRUDBase, FilterDef
from shared.models.crud.route_segments import RouteSegmentCreate, RouteSegmentPatch
from shared.orm.company import CompanyModel
from shared.orm.route import PriceModel, RouteModel, RouteType, ServicePriceModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload


@dataclass(frozen=True)
class RouteSegmentTopCompany:
    company_id: int
    name: str
    count: int


@dataclass(frozen=True)
class RouteSegmentStats:
    total_segments: int
    by_type: dict[str, int]
    by_is_through: dict[str, int]
    by_container_owner: dict[str, int]
    top_companies: list[RouteSegmentTopCompany]


class CRUDRouteSegment(CRUDBase[RouteModel, RouteSegmentCreate, RouteSegmentPatch]):
    model = RouteModel
    create_schema = RouteSegmentCreate
    patch_schema = RouteSegmentPatch
    not_found_name = "Route segment"
    non_column_fields = frozenset({"prices", "services"})
    load_options = (selectinload(RouteModel.prices), selectinload(RouteModel.services))
    list_filters = (
        FilterDef("company_id", (RouteModel.company_id,), "eq", int),
        FilterDef("start_point_id", (RouteModel.start_point_id,), "eq", int),
        FilterDef("end_point_id", (RouteModel.end_point_id,), "eq", int),
        FilterDef(
            "type",
            (RouteModel.type,),
            "eq",
            str,
            "Filter by type (SEA/RAIL/TRUCK)",
            converter=lambda value: RouteType(str(value).upper()),
        ),
    )

    async def on_create(
        self, session: AsyncSession, model: RouteModel, data: RouteSegmentCreate
    ) -> None:
        for price in data.prices:
            session.add(PriceModel(route_id=model.id, **price.model_dump()))
        for service in data.services:
            session.add(ServicePriceModel(route_id=model.id, **service.model_dump()))

    async def on_update(
        self, session: AsyncSession, model: RouteModel, data: RouteSegmentCreate
    ) -> None:
        for old_price in list(model.prices):
            await session.delete(old_price)
        for old_service in list(model.services):
            await session.delete(old_service)
        # Flush deletes first: replacement rows can reuse the same
        # (route_id, container_id) unique keys as the deleted ones. Assign
        # the collections (not just session.add) so already-loaded
        # relationships in the identity map see the replacements.
        await session.flush()
        model.prices = [PriceModel(route_id=model.id, **price.model_dump()) for price in data.prices]
        model.services = [
            ServicePriceModel(route_id=model.id, **service.model_dump()) for service in data.services
        ]

    async def before_delete(self, session: AsyncSession, model: RouteModel) -> None:
        for price in list(model.prices):
            await session.delete(price)
        for service in list(model.services):
            await session.delete(service)

    async def stats(self, session: AsyncSession) -> RouteSegmentStats:
        total = (await session.execute(select(func.count(RouteModel.id)))).scalar() or 0

        type_result = await session.execute(
            select(RouteModel.type, func.count(RouteModel.id)).group_by(RouteModel.type)
        )
        by_type = {str(row[0].value): row[1] for row in type_result}

        through_result = await session.execute(
            select(RouteModel.is_through, func.count(RouteModel.id)).group_by(RouteModel.is_through)
        )
        by_is_through = {str(row[0]).lower(): row[1] for row in through_result}

        owner_result = await session.execute(
            select(RouteModel.container_owner, func.count(RouteModel.id)).group_by(
                RouteModel.container_owner
            )
        )
        by_container_owner = {str(row[0].value): row[1] for row in owner_result}

        cnt_col = func.count(RouteModel.id).label("cnt")
        companies_stmt = (
            select(RouteModel.company_id, CompanyModel.name, cnt_col)
            .join(CompanyModel, RouteModel.company_id == CompanyModel.id)
            .group_by(RouteModel.company_id, CompanyModel.name)
            .order_by(cnt_col.desc())
            .limit(20)
        )
        companies_result = await session.execute(companies_stmt)
        top_companies = [
            RouteSegmentTopCompany(company_id=int(row[0]), name=str(row[1]), count=int(row[2]))
            for row in companies_result
        ]

        return RouteSegmentStats(
            total_segments=total,
            by_type=by_type,
            by_is_through=by_is_through,
            by_container_owner=by_container_owner,
            top_companies=top_companies,
        )


crud_route_segments = CRUDRouteSegment()
