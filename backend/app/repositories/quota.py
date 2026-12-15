"""Usage counters with an atomic reserve and an idempotent refund. See docs/QUOTAS.md section 4.

Correctness rests on three database facts, not on application locking:
  - `usage_charges (source_type, source_id, feature_key)` is unique, so the same source cannot be charged
    twice and a retried request cannot double-charge.
  - the reserve is one conditional `UPDATE ... WHERE used + n <= limit`, which takes the row lock, so two
    simultaneous requests cannot both succeed when only one unit remains.
  - `usage_counters.used >= 0` is a CHECK constraint.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.billing import UsageCharge, UsageCounter


class ReserveOutcome(StrEnum):
    CHARGED = "charged"
    ALREADY_CHARGED = "already_charged"  # same source seen before: nothing new was taken
    EXHAUSTED = "exhausted"


@dataclass(frozen=True)
class ReserveResult:
    outcome: ReserveOutcome
    used: int  # counter value after the attempt


class QuotaRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def used(self, user_id: uuid.UUID, feature: str, period_key: str) -> int:
        stmt = select(UsageCounter.used).where(
            UsageCounter.user_id == user_id,
            UsageCounter.feature_key == feature,
            UsageCounter.period_key == period_key,
        )
        return int((await self.db.execute(stmt)).scalar_one_or_none() or 0)

    async def reserve(
        self,
        *,
        user_id: uuid.UUID,
        feature: str,
        period_key: str,
        amount: int,
        limit: int,
        source_type: str,
        source_id: str,
    ) -> ReserveResult:
        """Take `amount` units if `used + amount <= limit`. Commits on success, rolls back otherwise."""
        if amount < 0:
            raise ValueError("amount must not be negative")
        charge = (
            await self.db.execute(
                insert(UsageCharge)
                .values(
                    user_id=user_id,
                    feature_key=feature,
                    period_key=period_key,
                    amount=amount,
                    source_type=source_type,
                    source_id=source_id,
                )
                .on_conflict_do_nothing(constraint="uq_usage_charges_source_type_source_id_feature_key")
                .returning(UsageCharge.id)
            )
        ).scalar_one_or_none()
        if charge is None:
            await self.db.rollback()
            return ReserveResult(
                ReserveOutcome.ALREADY_CHARGED, await self.used(user_id, feature, period_key)
            )

        await self.db.execute(
            insert(UsageCounter)
            .values(user_id=user_id, feature_key=feature, period_key=period_key, used=0)
            .on_conflict_do_nothing(constraint="uq_usage_counters_user_id_feature_key_period_key")
        )
        updated = (
            await self.db.execute(
                update(UsageCounter)
                .where(
                    UsageCounter.user_id == user_id,
                    UsageCounter.feature_key == feature,
                    UsageCounter.period_key == period_key,
                    UsageCounter.used + amount <= limit,
                )
                .values(used=UsageCounter.used + amount, updated_at=func.now())
                .returning(UsageCounter.used)
            )
        ).scalar_one_or_none()
        if updated is None:
            await self.db.rollback()  # also removes the charge row inserted above
            return ReserveResult(ReserveOutcome.EXHAUSTED, await self.used(user_id, feature, period_key))
        await self.db.commit()
        return ReserveResult(ReserveOutcome.CHARGED, int(updated))

    async def refund(self, *, source_type: str, source_id: str, feature: str, now: datetime) -> bool:
        """Give back a charge once. False means there was nothing to refund."""
        row = (
            await self.db.execute(
                update(UsageCharge)
                .where(
                    UsageCharge.source_type == source_type,
                    UsageCharge.source_id == source_id,
                    UsageCharge.feature_key == feature,
                    UsageCharge.status == "charged",
                )
                .values(status="refunded", refunded_at=now)
                .returning(UsageCharge.user_id, UsageCharge.period_key, UsageCharge.amount)
            )
        ).one_or_none()
        if row is None:
            await self.db.rollback()
            return False
        user_id, period_key, amount = row
        await self.db.execute(
            update(UsageCounter)
            .where(
                UsageCounter.user_id == user_id,
                UsageCounter.feature_key == feature,
                UsageCounter.period_key == period_key,
            )
            .values(used=func.greatest(UsageCounter.used - amount, 0), updated_at=func.now())
        )
        await self.db.commit()
        return True
