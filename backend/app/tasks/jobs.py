"""Starting background work. The API depends on this small interface, not on Celery.

In production a Celery worker runs the job. In tests an in-process runner does, so a test can check
the whole flow without a broker.
"""

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from typing import Protocol

log = logging.getLogger(__name__)
EVALUATE_TASK = "ielts.evaluate"
TUTOR_REPORT_TASK = "tutor.report"


class JobQueue(Protocol):
    async def enqueue_evaluation(self, test_id: uuid.UUID) -> None:
        """Ask for the report of a finished test to be produced. Safe to call more than once."""
        ...

    async def enqueue_tutor_report(self, session_id: uuid.UUID) -> None:
        """Ask for the end-of-session feedback of a tutor conversation. Safe to call more than once."""
        ...


class CeleryJobQueue:
    """Publishes by task name, so the API process does not import the worker's code or settings."""

    async def enqueue_evaluation(self, test_id: uuid.UUID) -> None:
        def publish() -> None:
            from app.tasks.celery_app import celery_app

            celery_app.send_task(EVALUATE_TASK, args=[str(test_id)])

        try:
            await asyncio.to_thread(publish)
        except Exception:
            # The test stays 'processing' and 'pending', and the periodic sweep publishes it again.
            log.exception("could not queue the evaluation", extra={"test_id": str(test_id)})

    async def enqueue_tutor_report(self, session_id: uuid.UUID) -> None:
        def publish() -> None:
            from app.tasks.celery_app import celery_app

            celery_app.send_task(TUTOR_REPORT_TASK, args=[str(session_id)])

        try:
            await asyncio.to_thread(publish)
        except Exception:
            # The session stays 'pending', and the periodic sweep publishes it again.
            log.exception("could not queue the tutor report", extra={"session_id": str(session_id)})


class InlineJobQueue:
    """Runs the job right away in this process. For tests and local development without a worker."""

    def __init__(self, runner: Callable[[uuid.UUID], Awaitable[None]] | None = None) -> None:
        self.runner = runner
        self.queued: list[uuid.UUID] = []
        self.tutor_runner: Callable[[uuid.UUID], Awaitable[None]] | None = None
        self.tutor_queued: list[uuid.UUID] = []

    async def enqueue_evaluation(self, test_id: uuid.UUID) -> None:
        self.queued.append(test_id)
        if self.runner is not None:
            await self.runner(test_id)

    async def enqueue_tutor_report(self, session_id: uuid.UUID) -> None:
        self.tutor_queued.append(session_id)
        if self.tutor_runner is not None:
            await self.tutor_runner(session_id)
