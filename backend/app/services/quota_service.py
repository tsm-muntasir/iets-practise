"""What a user may use, what they have used, and taking units from the allowance.

Only the server decides. Limits come from the resolved entitlements (plan, override, global caps) so an
admin changing them takes effect on the next request with no code change. Counters are per user, so
opening more sessions or devices cannot multiply an allowance.
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.quota import (
    Allowance,
    Feature,
    billing_period_key,
    calendar_month_period_key,
    calendar_month_resets_at,
    daily_period_key,
    daily_resets_at,
    minutes_to_seconds,
)
from app.repositories.quota import QuotaRepository, ReserveOutcome
from app.services.plan_service import PlanService, ResolvedPlan


def utcnow() -> datetime:
    return datetime.now(UTC)


class QuotaExceeded(AppError):
    status_code = 402
    code = "quota_exceeded"


def _limit_for(feature: Feature, entitlements: dict[str, Any]) -> int:
    if feature is Feature.SPEAKING_SECONDS:
        return minutes_to_seconds(int(entitlements["speaking_minutes_per_day"]))
    if feature is Feature.MOCK_TESTS:
        return int(entitlements["mock_tests_per_month"])
    return int(entitlements["ai_text_requests_per_day"])


def period_for(feature: Feature, resolved: ResolvedPlan, now: datetime) -> tuple[str, datetime]:
    """(period key, when it resets).

    Daily features use the UTC day. Mock tests follow the billing period when a paid subscription
    grants the plan, and the UTC calendar month otherwise."""
    if feature is not Feature.MOCK_TESTS:
        return daily_period_key(now), daily_resets_at(now)
    sub = resolved.subscription
    if sub is not None and sub.current_period_start is not None and sub.current_period_end is not None:
        return billing_period_key(str(sub.id), sub.current_period_start.date()), sub.current_period_end
    return calendar_month_period_key(now), calendar_month_resets_at(now)


class QuotaService:
    def __init__(self, db: AsyncSession, clock: Callable[[], datetime] = utcnow) -> None:
        self.db, self.clock = db, clock
        self.plans = PlanService(db)
        self.repo = QuotaRepository(db)

    async def allowances(self, user_id: uuid.UUID) -> list[Allowance]:
        now = self.clock()
        resolved = await self.plans.resolve(user_id, now)
        result: list[Allowance] = []
        for feature in Feature:
            key, resets = period_for(feature, resolved, now)
            used = await self.repo.used(user_id, feature.value, key)
            result.append(
                Allowance(feature.value, _limit_for(feature, resolved.entitlements), used, key, resets)
            )
        return result

    async def reserve(
        self, user_id: uuid.UUID, feature: Feature, amount: int, *, source_type: str, source_id: str
    ) -> Allowance:
        """Take `amount` units, or raise QuotaExceeded (HTTP 402) with what is left and when it resets."""
        now = self.clock()
        resolved = await self.plans.resolve(user_id, now)
        key, resets = period_for(feature, resolved, now)
        limit = _limit_for(feature, resolved.entitlements)
        plan_code = resolved.plan.code  # read now: a rejected reserve rolls back and expires loaded objects
        outcome = await self.repo.reserve(
            user_id=user_id,
            feature=feature.value,
            period_key=key,
            amount=amount,
            limit=limit,
            source_type=source_type,
            source_id=source_id,
        )
        allowance = Allowance(feature.value, limit, outcome.used, key, resets)
        if outcome.outcome is ReserveOutcome.EXHAUSTED:
            raise QuotaExceeded(
                "You have used your allowance for now.",
                details={
                    "feature": feature.value,
                    "limit": limit,
                    "used": outcome.used,
                    "remaining": allowance.remaining,
                    "resets_at": resets.isoformat(),
                    "plan": plan_code,
                },
            )
        return allowance

    async def refund(self, feature: Feature, *, source_type: str, source_id: str) -> bool:
        return await self.repo.refund(
            source_type=source_type, source_id=source_id, feature=feature.value, now=self.clock()
        )
