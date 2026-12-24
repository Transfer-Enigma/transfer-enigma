import asyncio
import datetime
import logging
from collections.abc import Iterable

from data.fesco import api_client
from data.internal import aggregators
from entrypoints.user.schemas.errors import RouteError
from entrypoints.user.schemas.form_requests import CalculateFormRequest
from entrypoints.user.schemas.routes import NormalizedRoutes
from services.routes.alternatives import fetch_alternative_map
from services.routes.analogues import apply_service_estimates
from services.routes.cargo import apply_guard_to_routes, compute_cargo_check, find_guard_service_id
from services.routes.rental import apply_soc_rental
from shared.models.route_entities import RouteResult

logger = logging.getLogger(__name__)


def _strip_demo_fields(routes: NormalizedRoutes, excluded_fields: Iterable[str] | None = None) -> None:
    if excluded_fields is None:
        return

    for route in routes:
        segments = route[0]
        for segment in segments:
            for field in excluded_fields:
                setattr(segment, field, None)


def _exact_segment_count(route: RouteResult, requested_size: int, requested_type: str) -> int:
    return sum(
        1
        for segment in route.segments
        if any(
            price.container is not None
            and price.container.size == requested_size
            and str(getattr(price.container.type, "value", price.container.type)).upper() == requested_type
            for price in segment.prices
        )
    )


def prefer_requested_container_prices(
    routes: Iterable[RouteResult],
    container_type: str,
) -> list[RouteResult]:
    requested_size = int(container_type[:2])
    requested_type = container_type[2:]
    materialized = routes if isinstance(routes, list) else list(routes)
    for route in materialized:
        for segment in route.segments:
            if not segment.prices:
                continue
            exact = [
                price
                for price in segment.prices
                if price.container is not None
                and price.container.size == requested_size
                and str(getattr(price.container.type, "value", price.container.type)).upper() == requested_type
            ]
            if exact:
                segment.prices = exact
                segment.container_substituted = False
            elif container_type == "40DC" and any(
                price.container is not None
                and price.container.size == 40
                and str(getattr(price.container.type, "value", price.container.type)).upper() == "HC"
                for price in segment.prices
            ):
                # Only the 40DC-to-HC fallback is labelled as a substitution.
                segment.container_substituted = True

    # FESCO fetches DC and HC offers separately; keep the exactest copy of each offer.
    best_by_key: dict[tuple, RouteResult] = {}
    order: list[tuple] = []
    for route in materialized:
        key = tuple(
            (
                segment.id,
                segment.company,
                segment.startPointName,
                segment.endPointName,
                str(segment.effectiveFrom),
                str(segment.effectiveTo),
            )
            for segment in route.segments
        )
        current = best_by_key.get(key)
        if current is None:
            best_by_key[key] = route
            order.append(key)
        elif _exact_segment_count(route, requested_size, requested_type) > _exact_segment_count(
            current, requested_size, requested_type
        ):
            best_by_key[key] = route

    deduped = [best_by_key[key] for key in order]
    if isinstance(routes, list):
        routes[:] = deduped
    return deduped


async def _get_routes(
    modul,
    date: datetime.date,
    departure: str | int,
    destination: str | int,
    container_weight: float,
    container_type: str,
    *,
    head_truck: bool = False,
    tail_truck: bool = False,
    with_estimates: bool = False,
    via_alternative_port: bool = False,
    with_rental: bool = False,
    rental_usage_days: int | None = None,
) -> Iterable[RouteResult]:
    containers = await modul.get_containers(date, departure, destination)
    container_ids = modul.search_container_ids(
        containers,
        container_weight,
        container_type,
    )
    if not container_ids:
        logger.warning("No matching containers for %s-%s", departure, destination)
        return []
    routes = list(await modul.find_all_paths(
        date, departure, destination, container_ids,
        head_truck=head_truck,
        tail_truck=tail_truck,
    ))
    routes = prefer_requested_container_prices(routes, container_type)
    if via_alternative_port:
        for route in routes:
            if route.segments:
                route.segments[-1].arrived_via_alternative_port = True
    if with_estimates:
        await apply_service_estimates(routes, date)
    if with_rental and isinstance(departure, int):
        await apply_soc_rental(routes, date, container_ids, departure, rental_usage_days)
    return routes


def _build_calculation_coros(
    request: CalculateFormRequest,
    alternative_map: dict[int, list[int]] | None = None,
):
    head_truck = request.headTruck
    tail_truck = request.tailTruck

    destinations: list[tuple[int, bool]] = []
    for destination_id in request.destinationInternalIds:
        destinations.append((destination_id, False))
        destinations.extend(
            (alternative_id, True)
            for alternative_id in (alternative_map or {}).get(destination_id, [])
        )

    internal_pairs: list[tuple[int, bool, bool]] = []
    for destination_id, is_alternative in destinations:
        internal_pairs.append((destination_id, is_alternative, False))
        if tail_truck:
            internal_pairs.append((destination_id, is_alternative, True))

    internal_coros = [
        _get_routes(
            aggregators,
            request.dispatchDate,
            departure_id,
            destination_id,
            request.cargoWeight,
            request.containerType,
            head_truck=head_truck,
            tail_truck=use_tail_truck,
            with_estimates=True,
            via_alternative_port=is_alternative,
            with_rental=request.containerRental,
            rental_usage_days=request.rentalUsageDays,
        )
        for destination_id, is_alternative, use_tail_truck in internal_pairs
        for departure_id in request.departureInternalIds
    ]
    external_coros = [
        _get_routes(
            api_client,
            request.dispatchDate,
            departure_id,
            destination_id,
            request.cargoWeight,
            request.containerType,
            head_truck=head_truck,
            tail_truck=tail_truck,
        )
        for destination_id in request.destinationExternalIds
        for departure_id in request.departureExternalIds
    ]
    return internal_coros, external_coros


async def calculate_routes(request: CalculateFormRequest) -> tuple[list[RouteResult], list[RouteError]]:
    alternative_map = (
        await fetch_alternative_map(request.destinationInternalIds)
        if request.viaAlternativePorts
        else {}
    )
    internal_coros, external_coros = _build_calculation_coros(request, alternative_map)

    logger.info(
        "Calculating routes: %d internal / %d external pairs",
        len(internal_coros),
        len(external_coros),
    )

    internal_result, external_result = await asyncio.gather(
        asyncio.gather(*internal_coros, return_exceptions=True),
        asyncio.gather(*external_coros, return_exceptions=True),
    )
    result = [(False, i) for i in internal_result] + [(True, i) for i in external_result]

    routes: list[RouteResult] = []
    errors: list[RouteError] = []
    source_map = ("internal", "external")

    for is_external, coro_result in result:
        if isinstance(coro_result, BaseException):
            source = source_map[int(is_external)]
            logger.error("Route %s: calculation failed", source, exc_info=coro_result)
            errors.append(RouteError(
                error_type=str(type(coro_result)),
                error_text=str(coro_result),
                source=source,
            ))
        elif coro_result:
            res = list(coro_result)
            if res:
                routes.extend(res)

    if request.cargoCodes:
        cargo_check = await compute_cargo_check(request.cargoCodes, request.sanctionsMode)
        guard_service_id = await find_guard_service_id() if cargo_check.guard_status == "required" else None
        apply_guard_to_routes(routes, cargo_check, guard_service_id)

    logger.info("Result: %d routes, %d errors", len(routes), len(errors))
    return routes, errors


async def calculate_routes_stream(request: CalculateFormRequest):
    alternative_map = (
        await fetch_alternative_map(request.destinationInternalIds)
        if request.viaAlternativePorts
        else {}
    )
    internal_coros, external_coros = _build_calculation_coros(request, alternative_map)
    cargo_check = (
        await compute_cargo_check(request.cargoCodes, request.sanctionsMode)
        if request.cargoCodes
        else None
    )
    guard_service_id = (
        await find_guard_service_id()
        if cargo_check is not None and cargo_check.guard_status == "required"
        else None
    )
    source_map = ("internal", "external")

    async def _run_tagged(is_external: bool, coro):
        try:
            result = await coro
            return is_external, result, None
        except Exception as e:
            return is_external, None, e

    tagged = [
        _run_tagged(False, c) for c in internal_coros
    ] + [
        _run_tagged(True, c) for c in external_coros
    ]

    for future in asyncio.as_completed(tagged):
        is_external, result, error = await future
        if error:
            source = source_map[int(is_external)]
            logger.error("Route %s: calculation failed", source, exc_info=error)
            yield RouteError(
                error_type=type(error).__name__,
                error_text=str(error),
                source=source,
            )
        elif result:
            for route in list(result):
                if cargo_check is not None:
                    apply_guard_to_routes([route], cargo_check, guard_service_id)
                yield route
