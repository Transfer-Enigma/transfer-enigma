import asyncio
import datetime
from contextlib import suppress
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from scheduler import main as scheduler_main
from scheduler import runner
from scheduler.jobs import update_rates
from scheduler.runner import run_job
from shared.database import Database
from shared.orm.job_log import JobLogModel
from sqlalchemy import select


@pytest.mark.asyncio
async def test_init_runtime_awaits_database_and_redis_init():
    database = MagicMock()
    database.init = AsyncMock()
    redis_client = MagicMock()
    redis_client.init = AsyncMock()
    registry = MagicMock()
    registry.load = AsyncMock()

    with (
        patch("scheduler.runner.get_database", return_value=database),
        patch("scheduler.runner.get_redis_client", return_value=redis_client),
        patch("scheduler.runner.get_cache_registry", return_value=registry),
        patch("scheduler.runner.reconcile_stale_job_logs", new=AsyncMock()) as reconcile,
    ):
        await runner.init_runtime()

    database.init.assert_awaited_once()
    redis_client.init.assert_awaited_once()
    registry.load.assert_awaited_once()
    reconcile.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_job_records_completed_run(sqlite_db: Database):
    calls: list[str] = []

    async def fake_job() -> None:
        calls.append("ran")

    with patch("scheduler.runner.get_database", return_value=sqlite_db):
        status = await run_job("fake", jobs={"fake": (60, fake_job)})

    assert status == "completed"
    assert calls == ["ran"]

    async with sqlite_db.session_context() as session:
        (entry,) = (await session.execute(select(JobLogModel))).scalars().all()
    assert entry.job_name == "fake"
    assert entry.status == "completed"
    assert entry.started_at is not None
    assert entry.finished_at is not None
    assert entry.error_message is None


@pytest.mark.asyncio
async def test_run_job_records_failed_run(sqlite_db: Database):
    async def failing_job() -> None:
        raise RuntimeError("boom")

    with patch("scheduler.runner.get_database", return_value=sqlite_db):
        status = await run_job("failing", jobs={"failing": (60, failing_job)})

    assert status == "error"

    async with sqlite_db.session_context() as session:
        (entry,) = (await session.execute(select(JobLogModel))).scalars().all()
    assert entry.status == "error"
    assert entry.error_message is not None
    assert "RuntimeError: boom" in entry.error_message
    assert entry.finished_at is not None


@pytest.mark.asyncio
async def test_run_job_unknown_name_raises_value_error():
    async def fake_job() -> None:
        pass

    with pytest.raises(ValueError, match="Unknown job 'nope'.*available jobs: fake"):
        await run_job("nope", jobs={"fake": (60, fake_job)})


@pytest.mark.asyncio
async def test_run_job_records_cancelled_run(sqlite_db: Database):
    entered = asyncio.Event()

    async def blocked_job() -> None:
        entered.set()
        await asyncio.Event().wait()

    with patch("scheduler.runner.get_database", return_value=sqlite_db):
        task = asyncio.create_task(run_job("blocked", jobs={"blocked": (60, blocked_job)}))
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    async with sqlite_db.session_context() as session:
        (entry,) = (await session.execute(select(JobLogModel))).scalars().all()
    assert entry.status == "error"
    assert entry.error_message == "CancelledError: cancelled"
    assert entry.finished_at is not None


@pytest.mark.asyncio
async def test_reconcile_stale_job_logs_marks_only_stale_in_progress(sqlite_db: Database):
    base = datetime.datetime(2026, 12, 18, 12, 0, 0)
    async with sqlite_db.session_context() as session:
        session.add_all(
            [
                JobLogModel(
                    job_name="stale",
                    status="in_progress",
                    started_at=base - datetime.timedelta(hours=1),
                ),
                JobLogModel(job_name="fresh", status="in_progress", started_at=base),
                JobLogModel(
                    job_name="done",
                    status="completed",
                    started_at=base - datetime.timedelta(hours=2),
                    finished_at=base - datetime.timedelta(hours=2),
                ),
            ],
        )

    with patch("scheduler.runner.get_database", return_value=sqlite_db):
        marked = await runner.reconcile_stale_job_logs(started_before=base)

    assert marked == 1

    async with sqlite_db.session_context() as session:
        entries = {entry.job_name: entry for entry in (await session.execute(select(JobLogModel))).scalars().all()}
    assert entries["stale"].status == "error"
    assert entries["stale"].error_message == "interrupted"
    assert entries["stale"].finished_at is not None
    assert entries["fresh"].status == "in_progress"
    assert entries["fresh"].finished_at is None
    assert entries["done"].status == "completed"
    assert entries["done"].error_message is None


@pytest.mark.asyncio
async def test_run_job_final_status_write_failure_does_not_propagate(sqlite_db: Database):
    async def fake_job() -> None:
        pass

    failing_write = AsyncMock(side_effect=RuntimeError("db write failed"))
    with (
        patch("scheduler.runner.get_database", return_value=sqlite_db),
        patch("scheduler.runner._write_final_status", failing_write),
    ):
        status = await run_job("fake", jobs={"fake": (60, fake_job)})

    assert status == "completed"

    async with sqlite_db.session_context() as session:
        (entry,) = (await session.execute(select(JobLogModel))).scalars().all()
    assert entry.status == "in_progress"
    assert entry.finished_at is None


@pytest.mark.asyncio
async def test_run_loop_survives_job_crash_and_closes_runtime_on_cancel():
    close_runtime = AsyncMock()
    run_job_mock = AsyncMock(side_effect=RuntimeError("log write failed"))

    with (
        patch.object(scheduler_main, "init_runtime", new=AsyncMock()),
        patch.object(scheduler_main, "close_runtime", close_runtime),
        patch.object(scheduler_main, "run_job", run_job_mock),
        patch.object(scheduler_main, "TICK_SECONDS", 0.01),
    ):
        task = asyncio.create_task(scheduler_main.run_loop())
        await asyncio.sleep(0.05)
        assert not task.done()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    run_job_mock.assert_awaited()
    close_runtime.assert_awaited_once()


async def _cache_write_result(value: bool) -> bool:
    return value


@pytest.mark.asyncio
async def test_update_rates_job_refreshes_rates():
    async def fake_get_rates(dt_now=None):
        cache_task = asyncio.create_task(_cache_write_result(True))
        return {"USD": 90.0, "RUB": 1.0}, datetime.date(2026, 12, 18), cache_task

    with patch.object(update_rates, "get_rates_with_cache_write", fake_get_rates):
        await update_rates.main()


@pytest.mark.asyncio
async def test_update_rates_job_fails_when_cache_write_fails():
    async def fake_get_rates(dt_now=None):
        cache_task = asyncio.create_task(_cache_write_result(False))
        return {"USD": 90.0, "RUB": 1.0}, datetime.date(2026, 12, 18), cache_task

    with (
        patch.object(update_rates, "get_rates_with_cache_write", fake_get_rates),
        pytest.raises(RuntimeError, match="Failed to cache refreshed rates"),
    ):
        await update_rates.main()


@pytest.mark.asyncio
async def test_update_rates_job_fails_when_rates_served_from_cache():
    async def fake_get_rates(dt_now=None):
        return {"USD": 85.0, "RUB": 1.0}, datetime.date(2026, 12, 17), None

    with (
        patch.object(update_rates, "get_rates_with_cache_write", fake_get_rates),
        pytest.raises(RuntimeError, match="came from cache"),
    ):
        await update_rates.main()


@pytest.mark.asyncio
async def test_update_rates_job_waits_only_for_its_own_cache_task():
    unrelated_task = asyncio.create_task(asyncio.sleep(60))

    async def fake_get_rates(dt_now=None):
        cache_task = asyncio.create_task(_cache_write_result(True))
        return {"USD": 90.0, "RUB": 1.0}, datetime.date(2026, 12, 18), cache_task

    try:
        with patch.object(update_rates, "get_rates_with_cache_write", fake_get_rates):
            await update_rates.main()
        assert not unrelated_task.done()
    finally:
        unrelated_task.cancel()
        with suppress(asyncio.CancelledError):
            await unrelated_task


def test_update_rates_interval_is_shorter_than_rates_cache_ttl():
    interval_seconds = runner.JOBS["update_rates"][0]

    assert interval_seconds == 30 * 60
    assert interval_seconds < 3600
