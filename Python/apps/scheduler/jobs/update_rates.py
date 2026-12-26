import logging

from services.rates.get import get_rates_with_cache_write

logger = logging.getLogger(__name__)


async def main() -> None:
    rates, rates_date, cache_task = await get_rates_with_cache_write()
    if cache_task is None:
        msg = f"Rates for {rates_date} came from cache, not from CBR"
        raise RuntimeError(msg)
    if not await cache_task:
        msg = "Failed to cache refreshed rates"
        raise RuntimeError(msg)
    logger.info("Rates refreshed for %s (%s currencies)", rates_date, len(rates))
