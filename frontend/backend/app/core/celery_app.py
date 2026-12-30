"""Celery application (Redis broker). Postgres remains the source of truth: if Redis is
wiped, QUEUED jobs are re-enqueued by the maintenance task, and nothing is lost."""
from __future__ import annotations

from celery import Celery

from app.core.config import get_settings

_s = get_settings()

celery_app = Celery("emailsender", broker=_s.redis_url, backend=_s.redis_url, include=["app.workers.tasks"])
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_always_eager=_s.celery_eager,
    task_eager_propagates=True,
    result_expires=300,
    broker_connection_retry_on_startup=True,
    broker_connection_timeout=5,
    broker_transport_options={"visibility_timeout": 6 * 3600, "socket_connect_timeout": 5, "socket_timeout": 10},
    task_publish_retry_policy={"max_retries": 1, "interval_start": 0, "interval_step": 0.5, "interval_max": 1},
    # one task at a time per worker slot, no hoarding of scheduled (eta) tasks
    worker_prefetch_multiplier=1,
    task_acks_late=False,
    # warm shutdown (SIGTERM) lets the running send finish before the process exits
    worker_cancel_long_running_tasks_on_connection_loss=False,
    beat_schedule={
        "dispatch": {"task": "dispatch_tick", "schedule": float(_s.dispatch_interval_seconds)},
        "maintenance": {"task": "maintenance_tick", "schedule": float(_s.maintenance_interval_seconds)},
    },
)
