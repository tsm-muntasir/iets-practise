"""Background job for subscriptions. Registered with Celery in app/tasks/celery_app.py."""

import asyncio
import logging

from app.core.config import get_settings
from app.core.db import create_engine, create_session_factory
from app.services.quota_service import utcnow
from app.services.subscription_service import SubscriptionService
from app.tasks.celery_app import celery_app

log = logging.getLogger(__name__)


async def _sweep() -> int:
    settings = get_settings()
    engine = create_engine(settings.database_url)
    try:
        async with create_session_factory(engine)() as db:
            # No payment provider is needed to end what has run out.
            return await SubscriptionService(db, settings=settings, stripe=None, clock=utcnow).sweep()
    finally:
        await engine.dispose()


@celery_app.task(name="billing.sweep")  # type: ignore[untyped-decorator]
def sweep() -> dict[str, int]:
    """End prepaid passes and canceled subscriptions whose paid period is over."""
    ended = asyncio.run(_sweep())
    log.info("billing sweep finished", extra={"ended": ended})
    return {"ended": ended}
