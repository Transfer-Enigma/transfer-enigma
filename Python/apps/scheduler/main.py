"""Scheduler entrypoint.

Runs registered jobs on their intervals in a dedicated process:
python -m scheduler.main
"""

import asyncio
import logging
import signal
from contextlib import suppress

from scheduler.runner import JOBS, close_runtime, init_runtime, run_job
from shared.config import get_settings
from shared.logger import setup_logging

logger = logging.getLogger(__name__)

TICK_SECONDS = 60


def _register_stop_handlers(loop: asyncio.AbstractEventLoop, stop_event: asyncio.Event) -> list[signal.Signals]:
    registered_signals: list[signal.Signals] = []
    for signo in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(signo, stop_event.set)
            registered_signals.append(signo)
        except (OSError, RuntimeError, ValueError):
            logger.warning("Signal handler unavailable for %s", signo)
    return registered_signals


def _remove_stop_handlers(loop: asyncio.AbstractEventLoop, registered_signals: list[signal.Signals]) -> None:
    for signo in registered_signals:
        with suppress(OSError, RuntimeError, ValueError):
            loop.remove_signal_handler(signo)


async def _run_due_jobs(loop: asyncio.AbstractEventLoop, due_at: dict[str, float], stop_event: asyncio.Event) -> None:
    now = loop.time()
    for name, (interval_seconds, _) in JOBS.items():
        if stop_event.is_set() or now < due_at.get(name, 0.0):
            continue
        try:
            await run_job(name)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Job '%s' crashed", name)
        finally:
            due_at[name] = loop.time() + interval_seconds


async def run_loop() -> None:
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    registered_signals = _register_stop_handlers(loop, stop_event)

    try:
        await init_runtime()
        due_at: dict[str, float] = {}
        while not stop_event.is_set():
            await _run_due_jobs(loop, due_at, stop_event)
            with suppress(TimeoutError):
                await asyncio.wait_for(stop_event.wait(), timeout=TICK_SECONDS)
    finally:
        _remove_stop_handlers(loop, registered_signals)
        await close_runtime()


if __name__ == "__main__":
    setup_logging("scheduler", get_settings().LOG_LEVEL)
    asyncio.run(run_loop())
