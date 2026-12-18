import asyncio
import logging

from services.rates.get import get_rates

logger = logging.getLogger(__name__)


async def main() -> None:
    rates, rates_date = await get_rates()
    # get_rates schedules its cache write as a fire-and-forget task; drain it before this job ends.
    pending = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
    logger.info("Rates refreshed for %s (%s currencies)", rates_date, len(rates))
