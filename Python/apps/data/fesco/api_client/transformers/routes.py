import logging
from collections.abc import Iterable

from shared.models.route_entities import (
    ContainerItem,
    PriceItem,
    RouteResult,
    RouteSegment,
    ServiceItem,
)

from .containers import transform_container

logger = logging.getLogger(__name__)

_segment_types = {
    1: "rail",
    2: "sea",
    3: "truck",
}


def _check_currency(currency):
    return "RUB" if currency == "RUR" else currency


def transform_service(
    service: dict,
    container_descriptor: ContainerItem | None = None,
) -> ServiceItem | None:
    if service.get("group"):
        if not service.get("items"):
            logger.warning("FESCO: skipping service group — no items")
            return None

        service = service["items"][0]

    if "SegmentUID" not in service or "ServiceName" not in service:
        logger.warning("FESCO: skipping service — missing SegmentUID/ServiceName")
        return None

    return ServiceItem(
        segment_id=service["SegmentUID"],
        name=(
            service["ServiceType"][0]["ServiceTypeName"]
            if service.get("ServiceType")
            else service["ServiceName"]
        ),
        description=service["ServiceName"],
        hint=service.get("ServiceComment") or None,
        checked=service.get("checked", False),
        mandatory=service.get("Default", False) and not service.get("InclMainServicePrice", False),
        included=bool(service.get("InclMainServicePrice", False)),
        container=container_descriptor,
        currency=service["ContPrice"][0]["Currency"] if service.get("ContPrice") else None,
        price=(
            service["ContPrice"][0]["Price"] * service["ContPrice"][0]["Quantity"]
            if service.get("ContPrice")
            else None
        ),
    )


def transform_route(route: dict) -> RouteResult:
    container_descriptor = transform_container(route["Containers"][0])
    services = [
        item
        for item in (
            transform_service(service, container_descriptor)
            for service in route.get("Services", [])
        )
        if item
    ]
    segments: list[RouteSegment] = []

    for segm in route.get("Segments", []):
        cont_data = (segm.get("Containers") or [{}])[0]
        seg_type = _segment_types.get(segm.get("SegmentType"))

        seg = RouteSegment(
            id=segm["SegmentUID"],
            company="FESCO",
            type=seg_type,
            effectiveFrom=route["DateFrom"],
            effectiveTo=route["DateTo"],
            startPointCountry=segm["BeginCountryName"],
            startPointName=segm["BeginLocName"],
            endPointCountry=segm["FinishCountryName"],
            endPointName=segm["FinishLocName"],
            container_transfer_terms=route["BeginCond"] + route["FinishCond"] if seg_type == "sea" else None,
            container_owner="COC",
            prices=[PriceItem(
                value=cont_data["Price"],
                currency=_check_currency(cont_data.get("Currency", "USD")),
                container=container_descriptor,
            )] if cont_data.get("Price") is not None else [],
        )
        segments.append(seg)

    return RouteResult(segments=segments, services=services)


def transform_routes(routes: list[dict]) -> Iterable[RouteResult]:
    return map(transform_route, routes)
