"""Background jobs for the IELTS mock test. Registered with Celery in app/tasks/celery_app.py."""

import asyncio
import logging
import uuid
from typing import Any

from app.services.evaluation_service import EvaluationService, RetryEvaluation
from app.services.exam_service import ExamService
from app.services.retention import purge_expired_recordings
from app.speech.probe import measure_duration_ms
from app.tasks.celery_app import celery_app
from app.tasks.context import build_context
from app.tasks.jobs import CeleryJobQueue

log = logging.getLogger(__name__)
MAX_RETRIES = 3


async def evaluate(test_id: uuid.UUID, *, last_attempt: bool) -> str:
    ctx = build_context()
    try:
        if ctx.stt is None or ctx.storage is None or not ctx.gateway.configured:
            # Retrying cannot fix missing configuration. The sweep queues this test again every few
            # minutes, so it is picked up once an operator fixes the settings.
            log.error("cannot evaluate: speech recognition, storage or the AI model is not configured")
            return "skipped"
        service = EvaluationService(ctx.factory, gateway=ctx.gateway, stt=ctx.stt, storage=ctx.storage)
        return await service.run(test_id, last_attempt=last_attempt)
    finally:
        await ctx.close()


@celery_app.task(bind=True, name="ielts.evaluate", max_retries=MAX_RETRIES)  # type: ignore[untyped-decorator]
def evaluate_test(self: Any, test_id: str) -> str:
    """Make the report for a finished test. Retries with a growing delay if a provider is struggling."""
    attempt = int(self.request.retries)
    try:
        return asyncio.run(evaluate(uuid.UUID(test_id), last_attempt=attempt >= MAX_RETRIES))
    except RetryEvaluation as exc:
        raise self.retry(exc=exc, countdown=min(600, 30 * 2**attempt)) from exc


async def _sweep() -> dict[str, object]:
    ctx = build_context()
    try:
        async with ctx.factory() as db:
            service = ExamService(
                db,
                settings=ctx.settings,
                gateway=ctx.gateway,
                stt=ctx.stt,
                storage=ctx.storage,
                jobs=CeleryJobQueue(),
                probe=measure_duration_ms,
            )
            result: dict[str, object] = dict(await service.sweep())
        if ctx.storage is not None:
            result.update(await purge_expired_recordings(ctx.factory, ctx.storage))
        return result
    finally:
        await ctx.close()


@celery_app.task(name="ielts.sweep")  # type: ignore[untyped-decorator]
def sweep() -> dict[str, object]:
    """Move on tests nobody is looking at, queue reports that were never made, delete expired audio."""
    result = asyncio.run(_sweep())
    log.info("ielts sweep finished", extra=result)
    return result
