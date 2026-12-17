"""Recording that a learner practised, on their own calendar day. Feeds the streak and today's plan.

Best effort: a failure here is logged and never breaks the practice that triggered it.
"""

import logging
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.streaks import local_day
from app.models.identity import UserProfile
from app.models.learning import PracticeActivity

log = logging.getLogger(__name__)


async def record_activity(
    factory: async_sessionmaker[AsyncSession], user_id: uuid.UUID, kind: str, now: datetime
) -> None:
    try:
        async with factory() as db:
            tz = (
                await db.execute(select(UserProfile.timezone).where(UserProfile.user_id == user_id))
            ).scalar_one_or_none()
            day = local_day(now, tz)
            await db.execute(
                insert(PracticeActivity)
                .values(user_id=user_id, day=day, kind=kind, count=1)
                .on_conflict_do_update(
                    constraint="uq_practice_activity_user_id_day_kind",
                    set_={"count": PracticeActivity.count + 1},
                )
            )
            await db.commit()
    except Exception:
        log.exception("could not record practice activity", extra={"kind": kind})
