from shared.database import Base
from shared.models.route_entities import (
    ContainerItem,
    DropItem,
    PriceItem,
    RouteResult,
    RouteSegment,
    ServiceItem,
)
from shared.orm.container import ContainerModel
from shared.orm.drop import DropModel
from shared.orm.route import PriceModel, RouteModel


def _container_item_from_orm(container: ContainerModel) -> ContainerItem:
    return ContainerItem(
        id=container.id,
        type=str(container.type).strip().upper(),
        size=container.size,
        weight_from=container.weight_from,
        weight_to=container.weight_to,
        name=container.name,
    )


def _transform_container_from_orm(price: PriceModel) -> ContainerItem:
    return _container_item_from_orm(price.container)


def _segment_from_orm(route: RouteModel) -> RouteSegment:
    prices: list[PriceItem] = [
        PriceItem(
            container=_transform_container_from_orm(p),
            value=p.value,
            currency=p.currency,
            conversation_percents=p.conversation_percents,
        )
        for p in route.prices
    ]

    return RouteSegment(
        id=route.id,
        company=route.company.name,
        type=route.type.name,
        effectiveFrom=route.effective_from,
        effectiveTo=route.effective_to,
        startPointCountry=route.start_point.RU_country,
        startPointName=route.start_point.RU_city,
        endPointCountry=route.end_point.RU_country,
        endPointName=route.end_point.RU_city,
        comment=route.comment,
        timetable=route.timetable,
        container_transfer_terms=route.container_transfer_terms,
        container_shipment_terms=route.container_shipment_terms,
        container_owner=route.container_owner,
        prices=prices,
    )


def _services_from_segment(route: RouteModel, segment_id: int | str) -> list[ServiceItem]:
    # The lowest container id keeps the leg percent deterministic when price rows differ.
    prices = sorted(route.prices, key=lambda p: p.container_id or 0)
    conversation_percents = prices[0].conversation_percents if prices else 0.0
    return [
        ServiceItem(
            segment_id=segment_id,
            service_id=s.service_id,
            container_id=s.container_id,
            vat_included=s.vat_included,
            name=s.service.name,
            description=s.service.description,
            hint=s.service.hint,
            currency=s.currency,
            price=s.price,
            checked=s.service.default,
            mandatory=s.service.mandatory,
            conversation_percents=conversation_percents or 0.0,
            container=(_container_item_from_orm(s.container) if s.container is not None else None),
        )
        for s in route.services
    ]


def _drop_item_from_orm(drop_model: DropModel) -> DropItem:
    return DropItem(
        price=drop_model.price,
        conversation_percents=drop_model.conversation_percents,
        currency=drop_model.currency,
        container=(
            _container_item_from_orm(drop_model.container)
            if drop_model.container is not None
            else None
        ),
    )


def _route_from_orm(
    route_group: tuple[list[Base], list[DropModel], bool, bool],
) -> RouteResult:
    segments_raw, drop_models, may_route_be_invalid, has_drop_slot = route_group

    embedded_drop_off = False
    for segment in segments_raw:
        segment_type = getattr(segment, "type", None)
        if str(getattr(segment_type, "value", segment_type)).upper() == "SEA":
            embedded_drop_off = getattr(segment, "dropp_off_point_id", None) is not None
            break
    else:
        embedded_drop_off = bool(segments_raw) and (
            getattr(segments_raw[0], "dropp_off_point_id", None) is not None
        )

    all_services: list[ServiceItem] = []
    mapped_segments: list[RouteSegment] = []

    for segment in segments_raw:
        seg = _segment_from_orm(segment)
        mapped_segments.append(seg)
        all_services.extend(_services_from_segment(segment, seg.id))

    drop_options = [_drop_item_from_orm(drop_model) for drop_model in drop_models]

    return RouteResult(
        segments=mapped_segments,
        drop=drop_options[0] if drop_options else None,
        may_be_invalid=may_route_be_invalid,
        services=all_services,
        drop_off_required=has_drop_slot and not embedded_drop_off,
        drop_options=drop_options,
    )


def transform_routes(
    routes_and_drops: list[tuple[list[Base], list[DropModel], bool, bool]],
) -> list[RouteResult]:
    return [_route_from_orm(r) for r in routes_and_drops]
