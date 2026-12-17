"""Celery application. Redis is the broker and result backend."""

from celery import Celery

from app.core.config import settings
from app.core.logging import configure_logging

celery_app = Celery("support_agent", broker=settings.broker_url, backend=settings.result_backend,
                    include=["app.workers.email_tasks", "app.workers.document_tasks",
                             "app.workers.lead_tasks", "app.workers.export_tasks",
                             "app.workers.analytics_tasks"])
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_always_eager=settings.celery_task_always_eager,
    timezone="UTC",
    beat_schedule={
        "aggregate-daily-metrics": {"task": "analytics.aggregate_daily", "schedule": 3600.0},
        "purge-idempotency-keys": {"task": "maintenance.purge_idempotency_keys", "schedule": 6 * 3600.0},
    },
)
configure_logging(settings.log_level)
