import datetime
import logging
from collections.abc import Iterable

from services.rates.get import get_rates
from shared.database import get_database
from shared.models.route_entities import RouteResult, RouteSegment, ServiceItem
from shared.orm.rental import RentalRateModel
from shared.orm.route import RouteModel
from sqlalchemy import select
from sqlalchemy.orm import joinedload

logger = logging.getLogger(__name__)

RENTAL_SERVICE_NAME = "Аренда контейнера (SOC)"
OVERAGE_SERVICE_NAME = "Аренда контейнера (SOC) - сверхнормативные дни"
DEFAULT_CONVERSION_PERCENTS = 3.0


def _normalize_currency(currency: str | None) -> str | None:
    return currency.strip().upper() if currency else None


def _core_segments(route: RouteResult) -> list[RouteSegment]:
    return [segment for segment in route.segments if (segment.type or "").lower() != "truck"]


def _is_rental_eligible(route: RouteResult) -> bool:
    core = _core_segments(route)
    types = [(segment.type or "").upper() for segment in core]
    if not types:
        return False
    if "SEA" in types and set(types) <= {"SEA", "RAIL"}:
        return True
    if types == ["RAIL"]:
        only = core[0]
        return (only.startPointCountry or "").strip().upper() != (only.endPointCountry or "").strip().upper()
    return False


async def _convert(amount: float, from_currency: str, to_currency: str, rates_cache: list[dict]) -> float | None:
    if from_currency == to_currency:
        return amount
    if not rates_cache:
        rates, _ = await get_rates()
        rates_cache.append({key.upper(): value for key, value in rates.items()})
    rates = rates_cache[0]
    if from_currency in rates and to_currency in rates:
        return amount * rates[from_currency] / rates[to_currency]
    return None


def _rental_item(
    segment_id: int | str,
    name: str,
    price: float | None,
    currency: str | None,
    percents: float,
) -> ServiceItem:
    return ServiceItem(
        segment_id=segment_id,
        name=name,
        description="",
        price=price,
        currency=currency,
        checked=True,
        mandatory=True,
        conversation_percents=percents,
        is_rental=True,
    )


def _pickup_and_return(
    route: RouteResult,
    segment_by_id: dict[int, RouteModel],
) -> tuple[RouteSegment, int, int] | None:
    core = _core_segments(route)
    sea_segment = next((segment for segment in core if (segment.type or "").upper() == "SEA"), None)
    pickup_segment = sea_segment or core[0]
    pickup_row = segment_by_id.get(pickup_segment.id) if isinstance(pickup_segment.id, int) else None
    if pickup_row is None:
        return None

    return_point_id = None
    if sea_segment is not None and isinstance(sea_segment.id, int):
        sea_row = segment_by_id.get(sea_segment.id)
        if sea_row is not None and sea_row.dropp_off_point_id is not None:
            return_point_id = sea_row.dropp_off_point_id
    if return_point_id is None:
        last_row = segment_by_id.get(core[-1].id) if isinstance(core[-1].id, int) else None
        if last_row is None:
            return None
        return_point_id = last_row.end_point_id

    return pickup_segment, pickup_row.start_point_id, return_point_id


def _match_rate(
    rates_by_key: dict[tuple[int, int, int], list[RentalRateModel]],
    pickup_id: int,
    return_id: int,
    container_ids: list[int],
) -> RentalRateModel | None:
    for container_id in container_ids:
        candidates = rates_by_key.get((pickup_id, return_id, container_id), [])
        if candidates:
            return max(candidates, key=lambda rate: (rate.price is not None, rate.effective_from))
    return None


async def _build_rental_items(
    matched: RentalRateModel | None,
    pickup_segment: RouteSegment,
    requested_pickup_id: int | None,
    usage_days: int | None,
    rates_cache: list[dict],
) -> list[ServiceItem]:
    if matched is None:
        return [_rental_item(pickup_segment.id, RENTAL_SERVICE_NAME, None, None, 0.0)]

    percents = (
        matched.conversation_percents
        if matched.conversation_percents is not None
        else DEFAULT_CONVERSION_PERCENTS
    )
    rental_currency = _normalize_currency(matched.currency)
    item = _rental_item(pickup_segment.id, RENTAL_SERVICE_NAME, matched.price, rental_currency, percents)
    item.deposit_value = matched.deposit_value
    item.deposit_currency = _normalize_currency(matched.deposit_currency)
    item.rental_default_conversion = matched.conversation_percents is None
    if requested_pickup_id is not None and matched.pickup_point_id != requested_pickup_id:
        item.rental_pickup_mismatch = True
        item.rental_pickup_name = matched.pickup_point.RU_city or matched.pickup_point.city

    items = [item]
    if usage_days is not None:
        if matched.free_days is None or matched.daily_rate is None:
            items.append(_rental_item(pickup_segment.id, OVERAGE_SERVICE_NAME, None, None, percents))
        elif usage_days > matched.free_days:
            overage_amount = (usage_days - matched.free_days) * matched.daily_rate
            overage_currency = _normalize_currency(matched.daily_currency) or rental_currency
            converted: float | None = overage_amount
            if overage_currency is not None and rental_currency is not None and overage_currency != rental_currency:
                converted = await _convert(overage_amount, overage_currency, rental_currency, rates_cache)
            items.append(_rental_item(pickup_segment.id, OVERAGE_SERVICE_NAME, converted, rental_currency, percents))
    return items


async def apply_soc_rental(
    routes: Iterable[RouteResult],
    dispatch_date: datetime.date,
    container_ids: list[int],
    requested_pickup_id: int | None,
    usage_days: int | None,
) -> None:
    eligible = [route for route in routes if _is_rental_eligible(route)]
    if not eligible:
        return

    segment_ids = {
        segment.id
        for route in eligible
        for segment in _core_segments(route)
        if isinstance(segment.id, int)
    }
    if not segment_ids:
        return

    async with get_database().session_context() as session:
        segment_rows = (
            await session.execute(select(RouteModel).where(RouteModel.id.in_(segment_ids)))
        ).scalars().all()
        segment_by_id = {row.id: row for row in segment_rows}

        rate_rows = (
            await session.execute(
                select(RentalRateModel)
                .where(
                    RentalRateModel.container_id.in_(container_ids),
                    RentalRateModel.effective_from <= dispatch_date,
                    RentalRateModel.effective_to >= dispatch_date,
                )
                .options(joinedload(RentalRateModel.pickup_point))
            )
        ).scalars().all()

    rates_by_key: dict[tuple[int, int, int], list[RentalRateModel]] = {}
    for rate in rate_rows:
        rates_by_key.setdefault((rate.pickup_point_id, rate.return_point_id, rate.container_id), []).append(rate)

    rates_cache: list[dict] = []

    for route in eligible:
        resolved = _pickup_and_return(route, segment_by_id)
        if resolved is None:
            continue
        pickup_segment, pickup_id, return_id = resolved
        matched = _match_rate(rates_by_key, pickup_id, return_id, container_ids)
        route.services.extend(
            await _build_rental_items(matched, pickup_segment, requested_pickup_id, usage_days, rates_cache)
        )
