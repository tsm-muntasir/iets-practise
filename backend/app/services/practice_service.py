"""Today's practice: the streak, and a short plan built from facts about the learner."""

import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.daily_plan import Facts, plan_day, todays_minutes
from app.core.grammar import Mistake, summarise, weakest
from app.core.quota import Feature
from app.core.streaks import local_day, streak_stats
from app.models.identity import UserProfile
from app.models.learning import GrammarError, PracticeActivity, UserVocabulary
from app.models.practice import IeltsMockTest
from app.services.quota_service import QuotaService, utcnow

HISTORY_DAYS = 400


class PracticeService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.db, self.factory, self.clock = db, session_factory, clock

    async def today(self, user_id: uuid.UUID) -> dict[str, Any]:
        now = self.clock()
        profile = (
            await self.db.execute(select(UserProfile).where(UserProfile.user_id == user_id))
        ).scalar_one_or_none()
        tz = profile.timezone if profile else None
        today = local_day(now, tz)

        rows = (
            await self.db.execute(
                select(PracticeActivity.day, PracticeActivity.kind).where(
                    PracticeActivity.user_id == user_id,
                    PracticeActivity.day >= today - timedelta(days=HISTORY_DAYS),
                )
            )
        ).all()
        days = {day for day, _ in rows}
        done_today = frozenset(kind for day, kind in rows if day == today)
        streak = streak_stats(days, today)

        due_cards = (
            await self.db.execute(
                select(func.count())
                .select_from(UserVocabulary)
                .where(UserVocabulary.user_id == user_id, UserVocabulary.due_at <= now)
            )
        ).scalar_one()
        mistakes = (
            (
                await self.db.execute(
                    select(GrammarError)
                    .where(GrammarError.user_id == user_id)
                    .order_by(GrammarError.created_at.desc())
                    .limit(500)
                )
            )
            .scalars()
            .all()
        )
        weak = weakest(
            summarise([Mistake(m.category, m.said, m.better, m.explanation, m.created_at) for m in mistakes])
        )

        last_mock = (
            await self.db.execute(
                select(func.max(IeltsMockTest.started_at)).where(IeltsMockTest.user_id == user_id)
            )
        ).scalar_one()
        allowances = await QuotaService(self.db, self.clock).allowances(user_id)
        mock_left = next((a.remaining for a in allowances if a.feature == Feature.MOCK_TESTS.value), 0)

        tasks = plan_day(
            Facts(
                due_cards=int(due_cards),
                weak_category=weak.category if weak else None,
                weak_label=weak.label if weak else None,
                weak_count=weak.count if weak else 0,
                daily_minutes=profile.daily_minutes if profile else None,
                weekday=today.weekday(),
                mock_allowed=mock_left > 0,
                days_since_mock=(today - local_day(last_mock, tz)).days if last_mock else None,
                done_today=done_today,
            )
        )
        await self.db.commit()
        return {
            "date": today,
            "timezone": tz or "UTC",
            "streak": {
                "current": streak.current,
                "longest": streak.longest,
                "active_today": streak.active_today,
                "days_this_week": streak.days_this_week,
            },
            "tasks": [
                {
                    "kind": t.kind,
                    "title": t.title,
                    "reason": t.reason,
                    "minutes": t.minutes,
                    "path": t.path,
                    "done": t.done,
                    "suggested_mode": t.suggested_mode,
                }
                for t in tasks
            ],
            "minutes_left": todays_minutes(tasks),
            "minutes_are_estimates": True,
        }
