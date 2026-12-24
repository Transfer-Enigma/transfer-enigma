import asyncio
import datetime
import logging
from collections.abc import Iterable
from copy import deepcopy

from data.fesco import api_client
from data.internal import aggregators
from entrypoints.user.schemas.errors import RouteError
from entrypoints.user.schemas.form_requests import CalculateFormRequest
from entrypoints.user.schemas.routes import NormalizedRoutes
from services.routes.alternatives import fetch_alternative_map
from services.routes.analogues import apply_service_estimates
from services.routes.cargo import apply_guard_to_routes, compute_cargo_check, find_guard_service_id
from services.routes.rental import apply_soc_rental
from shared.models.container_designation import parse_container_designation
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


def _container_type_suffix(container) -> str:
    return str(getattr(container.type, "value", container.type)).strip().upper()


def _prices_for_container(prices, size: int, container_type: str):
    return [
        price
        for price in prices
        if price.container is not None
        and price.container.size == size
        and _container_type_suffix(price.container) == container_type
    ]


def _priced_segment_count(route: RouteResult) -> int:
    return sum(1 for segment in route.segments if segment.prices)


def _exact_segment_count(route: RouteResult, requested_size: int, requested_type: str) -> int:
    return sum(
        1
        for segment in route.segments
        if _prices_for_container(segment.prices, requested_size, requested_type)
    )


def _matches_route_container(container, size: int, container_type: str) -> bool:
    return (
        container is None
        or (container.size == size and _container_type_suffix(container) == container_type)
    )


def _filter_services(route: RouteResult, size: int, container_type: str) -> None:
    route.services = [
        service
        for service in route.services
        if _matches_route_container(service.container, size, container_type)
    ]


def _suffixes_of_segment(segment, size: int) -> set[str]:
    return {
        _container_type_suffix(price.container)
        for price in segment.prices
        if price.container is not None and price.container.size == size
    }


def _select_drop(route: RouteResult, size: int, container_type: str) -> None:
    options = route.drop_options or ([route.drop] if route.drop is not None else [])
    exact = [
        option
        for option in options
        if option.container is not None
        and option.container.size == size
        and _container_type_suffix(option.container) == container_type
    ]
    if exact:
        route.drop = exact[0]
        return
    general = [option for option in options if option.container is None]
    route.drop = general[0] if general else None


def _uniform_container_copies(
    route: RouteResult,
    requested_size: int,
    requested_type: str,
) -> list[RouteResult]:
    suffixes_by_segment = [
        _suffixes_of_segment(segment, requested_size)
        for segment in route.segments
    ]
    present_suffixes = [suffixes for suffixes in suffixes_by_segment if suffixes]
    if not present_suffixes:
        _filter_services(route, requested_size, requested_type)
        _select_drop(route, requested_size, requested_type)
        return [route]

    # Segments without any same-size price stay priceless and do not block a type.
    candidates = set.intersection(*present_suffixes)
    copies = []
    for suffix in sorted(candidates):
        is_exact = suffix == requested_type
        route_copy = route if len(candidates) == 1 and is_exact else deepcopy(route)
        for segment in route_copy.segments:
            segment.prices = _prices_for_container(segment.prices, requested_size, suffix)
            segment.container_substituted = not is_exact
        _filter_services(route_copy, requested_size, suffix)
        _select_drop(route_copy, requested_size, suffix)
        copies.append(route_copy)
    return copies


def _alternative_suffix_of_route(
    route: RouteResult,
    requested_size: int,
    requested_type: str,
) -> str | None:
    suffixes = {
        _container_type_suffix(price.container)
        for segment in route.segments
        for price in segment.prices
        if price.container is not None and price.container.size == requested_size
    }
    if len(suffixes) != 1:
        return None
    suffix = next(iter(suffixes))
    return suffix if suffix != requested_type else None


def _drop_matches_chosen_container(route: RouteResult, size: int, container_type: str) -> bool:
    if route.drop is None:
        return False
    container = getattr(route.drop, "container", None)
    return container is None or (
        container.size == size and _container_type_suffix(container) == container_type
    )


def _route_rank(
    route: RouteResult,
    size: int,
    chosen_type: str,
    requested_type: str,
) -> tuple[bool, int, int]:
    return (
        _drop_matches_chosen_container(route, size, chosen_type),
        _exact_segment_count(route, size, requested_type),
        _priced_segment_count(route),
    )


def _best_route_by_rank(
    routes: list[RouteResult],
    size: int,
    chosen_type: str,
    requested_type: str,
) -> RouteResult:
    best_route = routes[0]
    best_rank = _route_rank(best_route, size, chosen_type, requested_type)
    for route in routes[1:]:
        rank = _route_rank(route, size, chosen_type, requested_type)
        if rank > best_rank:
            best_route = route
            best_rank = rank
    return best_route


def _chosen_suffix_of_route(
    route: RouteResult,
    requested_size: int,
    requested_type: str,
) -> str | None:
    suffixes = {
        _container_type_suffix(price.container)
        for segment in route.segments
        for price in segment.prices
        if price.container is not None and price.container.size == requested_size
    }
    if len(suffixes) != 1:
        return None
    return next(iter(suffixes))


def _is_viable_route(route: RouteResult) -> bool:
    return not route.drop_off_required or route.drop is not None


def _collapse_route_group(group: list[RouteResult], size: int, requested_type: str) -> list[RouteResult]:
    routes_by_suffix: dict[str | None, list[RouteResult]] = {}
    for route in group:
        suffix = _chosen_suffix_of_route(route, size, requested_type)
        routes_by_suffix.setdefault(suffix, []).append(route)

    # Exact priority applies among viable copies: a required drop-off of a
    # matching type is part of viability, so a priceless-in-drop exact copy
    # does not suppress a viable alternative copy.
    viable_exact = [route for route in routes_by_suffix.get(requested_type, []) if _is_viable_route(route)]
    if viable_exact:
        return [_best_route_by_rank(viable_exact, size, requested_type, requested_type)]

    result = []
    for suffix, routes in routes_by_suffix.items():
        if suffix is None:
            continue
        viable = [route for route in routes if _is_viable_route(route)]
        if viable:
            result.append(_best_route_by_rank(viable, size, suffix, requested_type))
    if result:
        return result

    viable_passthrough = [route for route in routes_by_suffix.get(None, []) if _is_viable_route(route)]
    if viable_passthrough:
        return [_best_route_by_rank(viable_passthrough, size, requested_type, requested_type)]
    return []


def _collapse_duplicate_routes(
    expanded_routes: list[RouteResult],
    requested_size: int,
    requested_type: str,
) -> list[RouteResult]:
    # Collapse duplicate offers; copies of different alternative types stay separate.
    groups_by_key: dict[tuple, list[RouteResult]] = {}
    for route in expanded_routes:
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
        groups_by_key.setdefault(key, []).append(route)

    deduped: list[RouteResult] = []
    for group in groups_by_key.values():
        deduped.extend(_collapse_route_group(group, requested_size, requested_type))
    return deduped


def _exclude_routes_without_required_drop_off(
    routes: list[RouteResult],
    requested_size: int,
    requested_type: str,
) -> list[RouteResult]:
    # The drop-off is settled only after dedup: a surviving copy must carry a drop for its chosen type.
    filtered_routes: list[RouteResult] = []
    for route in routes:
        chosen_type = _alternative_suffix_of_route(route, requested_size, requested_type) or requested_type
        if route.drop is not None and route.drop.container is not None and not _matches_route_container(
            route.drop.container, requested_size, chosen_type
        ):
            route.drop = None
        if route.drop_off_required and route.drop is None:
            continue
        filtered_routes.append(route)
    return filtered_routes


def prefer_requested_container_prices(
    routes: Iterable[RouteResult],
    container_type: str,
) -> list[RouteResult]:
    requested_size, requested_type = parse_container_designation(container_type)
    materialized = routes if isinstance(routes, list) else list(routes)
    expanded_routes: list[RouteResult] = []
    for route in materialized:
        expanded_routes.extend(_uniform_container_copies(route, requested_size, requested_type))

    deduped = _collapse_duplicate_routes(expanded_routes, requested_size, requested_type)
    deduped = _exclude_routes_without_required_drop_off(deduped, requested_size, requested_type)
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
