"""Run a single scheduler job once: python -m scheduler.run_job <job name>."""

import argparse
import asyncio
import sys

from scheduler.runner import JOBS, init_runtime, run_job
from shared.config import get_settings
from shared.logger import setup_logging


async def _run(name: str) -> int:
    await init_runtime()
    status = await run_job(name)
    return 0 if status == "completed" else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run a scheduler job once")
    parser.add_argument("job_name", choices=sorted(JOBS))
    args = parser.parse_args()

    setup_logging("scheduler", get_settings().LOG_LEVEL)
    sys.exit(asyncio.run(_run(args.job_name)))
