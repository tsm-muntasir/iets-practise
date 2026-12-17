"""Scheduled housekeeping. Registered with Celery beat in app/tasks/celery_app.py."""

import asyncio
import logging
from datetime import UTC, datetime

from app.core.config import get_settings
from app.core.db import create_engine, create_session_factory
from app.services.account_service import purge_due_deletions, purge_expired_auth_rows
from app.storage.factory import build_storage
from app.tasks.celery_app import celery_app

log = logging.getLogger(__name__)


async def _run() -> dict[str, object]:
    engine = create_engine(get_settings().database_url)
    try:
        factory = create_session_factory(engine)
        now = datetime.now(UTC)
        async with factory() as db:
            deleted = await purge_due_deletions(db, now, build_storage(get_settings()))
        async with factory() as db:
            housekeeping = await purge_expired_auth_rows(db, now)
        return {"accounts_deleted": deleted, **housekeeping}
    finally:
        await engine.dispose()


@celery_app.task(name="accounts.purge")  # type: ignore[untyped-decorator]
def purge() -> dict[str, object]:
    """Delete accounts whose deletion grace period ended, and drop long-expired login rows."""
    result = asyncio.run(_run())
    log.info("account purge finished", extra=result)
    return result
