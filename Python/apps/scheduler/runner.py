import datetime
import logging
from collections.abc import Awaitable, Callable

from scheduler.jobs import update_rates
from services.cache.registry import get_cache_registry
from shared.database import get_database
from shared.orm.job_log import JobLogModel
from shared.redis_client import get_redis_client

logger = logging.getLogger(__name__)

JobFunc = Callable[[], Awaitable[None]]
ScheduledJob = tuple[int, JobFunc]

JOBS: dict[str, ScheduledJob] = {
    "update_rates": (24 * 60 * 60, update_rates.main),
}


async def init_runtime() -> None:
    get_redis_client().init()
    await get_cache_registry().load()


async def run_job(name: str, jobs: dict[str, ScheduledJob] | None = None) -> str:
    registry = JOBS if jobs is None else jobs
    _, func = registry[name]

    started_at = datetime.datetime.now()
    async with get_database().session_context() as session:
        entry = JobLogModel(job_name=name, status="in_progress", started_at=started_at)
        session.add(entry)
        await session.flush()
        log_id = entry.id

    status = "completed"
    error_message: str | None = None
    try:
        await func()
    except Exception as exc:
        logger.exception("Job '%s' failed", name)
        status = "error"
        error_message = str(exc)

    async with get_database().session_context() as session:
        entry = await session.get(JobLogModel, log_id)
        entry.status = status
        entry.finished_at = datetime.datetime.now()
        entry.error_message = error_message

    return status
