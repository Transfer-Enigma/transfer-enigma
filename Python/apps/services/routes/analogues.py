import datetime
import logging
from collections.abc import Iterable

from shared.database import get_database
from shared.models.route_entities import RouteResult, ServiceItem
from shared.orm.route import RouteModel, ServicePriceModel
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import joinedload

logger = logging.getLogger(__name__)


def _normalize_currency(currency: str | None) -> str | None:
    return currency.strip().upper() if currency else None


def _validity_label(route: RouteModel) -> str:
    def _day(value) -> str:
        return value.date().isoformat() if isinstance(value, datetime.datetime) else value.isoformat()

    return f"{_day(route.effective_from)} - {_day(route.effective_to)}"


def _target_services(routes: Iterable[RouteResult]) -> list[ServiceItem]:
    targets: list[ServiceItem] = []
    for route in routes:
        segment_ids = {segment.id for segment in route.segments}
        for service in route.services:
            if (
                service.segment_id in segment_ids
                and service.price is None
                and service.service_id is not None
                and not service.included
            ):
                targets.append(service)
    return targets


async def apply_service_estimates(routes: list[RouteResult], dispatch_date: datetime.date) -> None:
    targets = _target_services(routes)
    if not targets:
        return

    segment_ids = {service.segment_id for service in targets}
    service_ids = {service.service_id for service in targets}

    async with get_database().session_context() as session:
        segment_rows = (
            await session.execute(
                select(RouteModel)
                .where(RouteModel.id.in_(segment_ids))
                .options(
                    joinedload(RouteModel.company),
                    joinedload(RouteModel.start_point),
                    joinedload(RouteModel.end_point),
                )
            )
        ).scalars().unique().all()
        segment_by_id = {row.id: row for row in segment_rows}

        legs = {
            (row.type.value, row.start_point_id, row.end_point_id)
            for row in segment_rows
        }
        if not legs:
            return

        leg_conditions = [
            and_(
                RouteModel.type == leg_type,
                RouteModel.start_point_id == start_point_id,
                RouteModel.end_point_id == end_point_id,
            )
            for leg_type, start_point_id, end_point_id in legs
        ]
        candidate_rows = (
            await session.execute(
                select(ServicePriceModel, RouteModel)
                .join(RouteModel, RouteModel.id == ServicePriceModel.route_id)
                .where(
                    ServicePriceModel.service_id.in_(service_ids),
                    ServicePriceModel.price.isnot(None),
                    RouteModel.effective_from <= dispatch_date,
                    RouteModel.effective_to >= dispatch_date,
                    or_(*leg_conditions),
                )
                .options(
                    joinedload(RouteModel.company),
                    joinedload(RouteModel.start_point),
                    joinedload(RouteModel.end_point),
                )
            )
        ).unique().all()

    candidates_by_key: dict[tuple, list[tuple[ServicePriceModel, RouteModel]]] = {}
    for service_price, route_row in candidate_rows:
        leg = (route_row.type.value, route_row.start_point_id, route_row.end_point_id)
        candidates_by_key.setdefault((leg, service_price.service_id), []).append((service_price, route_row))

    for service in targets:
        target_route = segment_by_id.get(service.segment_id)
        if target_route is None:
            continue
        leg = (target_route.type.value, target_route.start_point_id, target_route.end_point_id)
        target_currency = _normalize_currency(service.currency)

        matches = [
            (service_price, route_row)
            for service_price, route_row in candidates_by_key.get((leg, service.service_id), [])
            if route_row.id != target_route.id
            and service_price.container_id == service.container_id
            and service_price.vat_included == service.vat_included
            and (target_currency is None or _normalize_currency(service_price.currency) == target_currency)
        ]
        if not matches:
            continue

        matches.sort(key=lambda item: (item[1].effective_from, -item[1].id), reverse=True)
        source_price, source_route = matches[0]

        service.price = source_price.price
        if service.currency is None:
            service.currency = source_price.currency
        service.estimated = True
        service.estimate_source_segment_id = source_route.id
        start_name = source_route.start_point.RU_city or source_route.start_point.city
        end_name = source_route.end_point.RU_city or source_route.end_point.city
        service.estimate_source_label = (
            f"{source_route.company.name}, {start_name} -> {end_name}, {_validity_label(source_route)}"
        )
