"""Celery application. Background jobs (audio processing, report generation, retention purge,
analytics snapshots) are added in later phases as modules under app/tasks and registered below.

Run a worker with: celery -A app.tasks.celery_app worker --loglevel=INFO
"""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery("speakmaster", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_acks_late=True,  # a task lost to a crashed worker is redelivered
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,  # long audio jobs should not be hoarded by one worker
    task_time_limit=600,
    task_soft_time_limit=540,
    broker_connection_retry_on_startup=True,
    result_expires=3600,
    timezone="UTC",
    enable_utc=True,
    task_default_queue="default",
    # Queues named in docs/ARCHITECTURE.md section 12. Only `default` has tasks so far.
    task_routes={},
    beat_schedule={
        # Hourly, so a deletion happens soon after its grace period ends.
        "accounts-purge": {"task": "accounts.purge", "schedule": 3600.0},
        # Every two minutes: apply exam deadlines, queue missing reports, delete expired audio.
        "ielts-sweep": {"task": "ielts.sweep", "schedule": 120.0},
        # Every five minutes: end idle tutor conversations and queue feedback that was never made.
        "tutor-sweep": {"task": "tutor.sweep", "schedule": 300.0},
        # Hourly: end prepaid passes and canceled subscriptions whose paid period is over.
        "billing-sweep": {"task": "billing.sweep", "schedule": 3600.0},
    },
    imports=("app.tasks.maintenance", "app.tasks.ielts", "app.tasks.tutor", "app.tasks.billing"),
)


@celery_app.task(name="system.ping")  # type: ignore[untyped-decorator]
def ping() -> str:
    """Used by the container health check to prove the worker is consuming tasks."""
    return "pong"
