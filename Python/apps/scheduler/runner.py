import asyncio
import datetime
import logging
from collections.abc import Awaitable, Callable

from scheduler.jobs import update_rates
from services.cache.registry import get_cache_registry
from shared.database import get_database
from shared.orm.job_log import JobLogModel, JobLogStatus
from shared.redis_client import get_redis_client
from sqlalchemy import select

logger = logging.getLogger(__name__)

JobFunc = Callable[[], Awaitable[None]]
ScheduledJob = tuple[int, JobFunc]

UPDATE_RATES_INTERVAL_SECONDS = 30 * 60

JOBS: dict[str, ScheduledJob] = {
    "update_rates": (UPDATE_RATES_INTERVAL_SECONDS, update_rates.main),
}


async def reconcile_stale_job_logs(started_before: datetime.datetime | None = None) -> int:
    if started_before is None:
        started_before = datetime.datetime.now()
    finished_at = datetime.datetime.now()

    async with get_database().session_context() as session:
        result = await session.execute(
            select(JobLogModel).where(
                JobLogModel.status == JobLogStatus.IN_PROGRESS.value,
                JobLogModel.started_at < started_before,
            ),
        )
        stale_entries = result.scalars().all()
        for entry in stale_entries:
            entry.status = JobLogStatus.ERROR.value
            entry.finished_at = finished_at
            entry.error_message = "interrupted"

    if stale_entries:
        logger.warning("Marked %s stale job runs as interrupted", len(stale_entries))
    return len(stale_entries)


async def init_runtime() -> None:
    process_started_at = datetime.datetime.now()
    await get_database().init()
    await get_redis_client().init()
    await get_cache_registry().load()
    await reconcile_stale_job_logs(started_before=process_started_at)


async def close_runtime() -> None:
    try:
        await get_database().close()
    except Exception:
        logger.exception("Failed to close the database")
    try:
        await get_redis_client().close()
    except Exception:
        logger.exception("Failed to close the Redis client")


async def _write_final_status(log_id: int, status: JobLogStatus, error_message: str | None) -> None:
    async with get_database().session_context() as session:
        entry = await session.get(JobLogModel, log_id)
        entry.status = status.value
        entry.finished_at = datetime.datetime.now()
        entry.error_message = error_message


async def _record_final_status(log_id: int, status: JobLogStatus, error_message: str | None) -> None:
    write_task = asyncio.ensure_future(_write_final_status(log_id, status, error_message))
    while not write_task.done():
        try:
            await asyncio.shield(write_task)
        except asyncio.CancelledError:
            continue
        except Exception:
            logger.exception("Failed to record the final status of job run %s", log_id)
            break


async def run_job(name: str, jobs: dict[str, ScheduledJob] | None = None) -> str:
    registry = JOBS if jobs is None else jobs
    if name not in registry:
        available_jobs = ", ".join(sorted(registry))
        msg = f"Unknown job '{name}'; available jobs: {available_jobs}"
        raise ValueError(msg)
    _, func = registry[name]

    started_at = datetime.datetime.now()
    async with get_database().session_context() as session:
        entry = JobLogModel(
            job_name=name,
            status=JobLogStatus.IN_PROGRESS.value,
            started_at=started_at,
        )
        session.add(entry)
        await session.flush()
        log_id = entry.id

    status = JobLogStatus.COMPLETED
    error_message: str | None = None
    cancelled_exc: asyncio.CancelledError | None = None
    try:
        await func()
    except asyncio.CancelledError as exc:
        logger.warning("Job '%s' cancelled", name)
        status = JobLogStatus.ERROR
        error_message = f"{type(exc).__name__}: cancelled"
        cancelled_exc = exc
    except Exception as exc:
        logger.exception("Job '%s' failed", name)
        status = JobLogStatus.ERROR
        error_message = f"{type(exc).__name__}: {exc}"
    finally:
        await _record_final_status(log_id, status, error_message)

    if cancelled_exc is not None:
        raise cancelled_exc
    return status.value
