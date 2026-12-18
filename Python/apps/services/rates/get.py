import asyncio
import datetime
import logging

from pycbrf.toolbox import ExchangeRates
from services.cache.registry import get_cache_registry
from shared.models.cache import CacheEntity

logger = logging.getLogger(__name__)

RATES_CACHE_PART = "latest"


async def _set_rates_cache(rates: dict[str, float], dt: datetime.date) -> bool:
    try:
        backend = get_cache_registry().backend(CacheEntity.RATES)
        task = backend.silent_set_async(
            RATES_CACHE_PART,
            data={"rates": rates, "date": dt.isoformat()},
            dump=True,
        )
        if task is None:
            logger.warning("Rates cache write already in progress for %s", dt)
            return False
        if await task:
            logger.info("Rates cached for %s", dt)
            return True
        logger.error("Failed to cache rates for %s", dt)
        return False
    except Exception:
        logger.exception("Failed to cache rates")
        return False


def _validate_fetched_rates(rates: dict[str, float]) -> None:
    if not rates or "USD" not in rates:
        msg = "CBR returned no usable rates: USD is missing"
        raise ValueError(msg)


async def get_rates_with_cache_write(
    dt_now: datetime.datetime | None = None,
) -> tuple[dict[str, float], datetime.date, asyncio.Task[bool] | None]:
    if dt_now is None:
        dt_now = datetime.datetime.now()

    today = dt_now.date()

    try:
        rates_obj = await asyncio.to_thread(ExchangeRates, dt_now)
        rates = {currency.code: float(currency.value) for currency in rates_obj.rates}
        _validate_fetched_rates(rates)
        rates["RUB"] = 1
        rates["RUR"] = 1
        rates["РУБ"] = 1

        cache_task = asyncio.create_task(_set_rates_cache(rates, today))
        return rates, today, cache_task
    except Exception:
        logger.warning("Failed to fetch rates from CBR API, trying cache fallback", exc_info=True)

    try:
        backend = get_cache_registry().backend(CacheEntity.RATES)
        cached = await backend.get(RATES_CACHE_PART)
        if cached is not None:
            cached_date = datetime.date.fromisoformat(cached["date"])
            logger.info("Returning cached rates from %s", cached_date)
            return cached["rates"], cached_date, None
    except Exception:
        logger.exception("Failed to read rates from cache fallback")

    msg = "No rates available from CBR API or cache"
    logger.error(msg)
    raise RuntimeError(msg)


async def get_rates(dt_now: datetime.datetime | None = None) -> tuple[dict[str, float], datetime.date]:
    rates, rates_date, _cache_task = await get_rates_with_cache_write(dt_now)
    return rates, rates_date
