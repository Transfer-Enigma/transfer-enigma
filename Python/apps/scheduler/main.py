"""Scheduler entrypoint.

Runs registered jobs on their intervals in a dedicated process:
python -m scheduler.main
"""

import asyncio
import logging

from scheduler.runner import JOBS, init_runtime, run_job
from shared.config import get_settings
from shared.logger import setup_logging

logger = logging.getLogger(__name__)

TICK_SECONDS = 60


async def run_loop() -> None:
    await init_runtime()
    due_at: dict[str, float] = {}
    while True:
        loop = asyncio.get_running_loop()
        now = loop.time()
        for name, (interval_seconds, _) in JOBS.items():
            if now >= due_at.get(name, 0.0):
                await run_job(name)
                due_at[name] = loop.time() + interval_seconds
        await asyncio.sleep(TICK_SECONDS)


if __name__ == "__main__":
    setup_logging("scheduler", get_settings().LOG_LEVEL)
    asyncio.run(run_loop())
