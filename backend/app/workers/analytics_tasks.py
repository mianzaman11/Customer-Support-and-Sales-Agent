import asyncio
from datetime import UTC, datetime, timedelta

from app.services.analytics_service import aggregate_day
from app.utils.idempotency import purge_expired
from app.workers.celery_app import celery_app
from app.workers.db import worker_session


async def _aggregate() -> int:
    today = datetime.now(UTC).date()
    async with worker_session() as session:
        # Yesterday is finalised; today is refreshed so the series is never far behind.
        await aggregate_day(session, today - timedelta(days=1))
        return await aggregate_day(session, today)


@celery_app.task(name="analytics.aggregate_daily")
def aggregate_daily_metrics_task() -> int:
    return asyncio.run(_aggregate())


async def _purge() -> int:
    async with worker_session() as session:
        return await purge_expired(session)


@celery_app.task(name="maintenance.purge_idempotency_keys")
def purge_idempotency_keys_task() -> int:
    return asyncio.run(_purge())
