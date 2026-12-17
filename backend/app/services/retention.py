"""Deleting recordings whose retention period has ended. Transcripts and reports are kept."""

import logging
from collections.abc import Callable
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.practice import IeltsMockTest, IeltsTestTurn, SpeakingRecording
from app.services.quota_service import utcnow
from app.storage.interfaces import ObjectStorage, StorageError

log = logging.getLogger(__name__)
STILL_NEEDED = ("part1", "part2_prep", "part2_speaking", "part3", "processing")


async def purge_expired_recordings(
    factory: async_sessionmaker[AsyncSession],
    storage: ObjectStorage,
    *,
    clock: Callable[[], datetime] = utcnow,
    limit: int = 500,
) -> dict[str, int]:
    """Remove audio past its retention date, leaving a tombstone row.

    Audio that has not been transcribed yet is kept even if its date has passed, because the report
    still needs it. A file that cannot be deleted is left for the next run.
    """
    now = clock()
    deleted = failed = 0
    async with factory() as db:
        rows = (
            (
                await db.execute(
                    select(SpeakingRecording)
                    .outerjoin(IeltsTestTurn, IeltsTestTurn.recording_id == SpeakingRecording.id)
                    .outerjoin(IeltsMockTest, IeltsMockTest.id == IeltsTestTurn.test_id)
                    .where(
                        SpeakingRecording.deleted_at.is_(None),
                        SpeakingRecording.storage_key.is_not(None),
                        SpeakingRecording.retention_expires_at < now,
                        or_(IeltsMockTest.id.is_(None), IeltsMockTest.phase.not_in(STILL_NEEDED)),
                    )
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        for recording in rows:
            assert recording.storage_key is not None
            try:
                await storage.delete(recording.storage_key)
            except StorageError:
                log.exception(
                    "could not delete an expired recording", extra={"recording_id": str(recording.id)}
                )
                failed += 1
                continue
            recording.storage_key = None
            recording.deleted_at = now
            deleted += 1
        await db.commit()
    return {"recordings_deleted": deleted, "recordings_failed": failed}
