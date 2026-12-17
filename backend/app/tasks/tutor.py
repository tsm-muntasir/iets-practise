"""Background jobs for the AI speaking tutor. Registered with Celery in app/tasks/celery_app.py."""

import asyncio
import logging
import uuid
from typing import Any

from app.services.tutor_service import RetryTutorReport, TutorReportService, TutorService
from app.speech.probe import measure_duration_ms
from app.tasks.celery_app import celery_app
from app.tasks.context import build_context
from app.tasks.jobs import CeleryJobQueue

log = logging.getLogger(__name__)
MAX_RETRIES = 3


async def make_report(session_id: uuid.UUID, *, last_attempt: bool) -> str:
    ctx = build_context()
    try:
        if not ctx.gateway.configured:
            # Retrying cannot fix missing configuration. The sweep queues it again every few minutes.
            log.error("cannot make tutor feedback: the AI model is not configured")
            return "skipped"
        service = TutorReportService(ctx.factory, gateway=ctx.gateway)
        return await service.run(session_id, last_attempt=last_attempt)
    finally:
        await ctx.close()


@celery_app.task(bind=True, name="tutor.report", max_retries=MAX_RETRIES)  # type: ignore[untyped-decorator]
def tutor_report(self: Any, session_id: str) -> str:
    """Write the end-of-session feedback. Retries with a growing delay when the provider is struggling."""
    attempt = int(self.request.retries)
    try:
        return asyncio.run(make_report(uuid.UUID(session_id), last_attempt=attempt >= MAX_RETRIES))
    except RetryTutorReport as exc:
        raise self.retry(exc=exc, countdown=min(600, 30 * 2**attempt)) from exc


async def _sweep() -> dict[str, object]:
    ctx = build_context()
    try:
        async with ctx.factory() as db:
            service = TutorService(
                db,
                session_factory=ctx.factory,
                settings=ctx.settings,
                gateway=ctx.gateway,
                stt=ctx.stt,
                tts=None,
                jobs=CeleryJobQueue(),
                limiter=_NoLimiter(),
                probe=measure_duration_ms,
            )
            return dict(await service.sweep())
    finally:
        await ctx.close()


class _NoLimiter:
    """The sweep never plays speech, so it never asks the limiter anything."""

    async def hit(self, key: str, limit: int, window_seconds: int) -> Any:
        raise RuntimeError("the sweep does not use the rate limiter")

    async def reset(self, key: str) -> None:
        raise RuntimeError("the sweep does not use the rate limiter")


@celery_app.task(name="tutor.sweep")  # type: ignore[untyped-decorator]
def sweep() -> dict[str, object]:
    """End idle conversations, and queue feedback that was never queued or got stuck."""
    result = asyncio.run(_sweep())
    log.info("tutor sweep finished", extra=result)
    return result
