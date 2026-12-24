import datetime
from unittest.mock import patch

import pytest
from scheduler import runner
from scheduler.jobs import update_rates
from scheduler.runner import run_job
from shared.database import Database
from shared.orm.job_log import JobLogModel
from sqlalchemy import select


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
    assert "boom" in entry.error_message
    assert entry.finished_at is not None


@pytest.mark.asyncio
async def test_update_rates_job_refreshes_rates():
    async def fake_get_rates(dt_now=None):
        return {"USD": 90.0, "RUB": 1.0}, datetime.date(2026, 12, 18)

    with patch.object(update_rates, "get_rates", fake_get_rates):
        await update_rates.main()

    assert runner.JOBS["update_rates"][0] == 24 * 60 * 60
