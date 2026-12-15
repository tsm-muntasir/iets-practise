"""Reads plans and resolves what a user is entitled to. Enforcement of quotas arrives in Phase 3 and 8."""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.entitlements import resolve_entitlements
from app.models.billing import PlanPrice, Subscription, SubscriptionPlan, UserEntitlementOverride

LIVE_STATUSES = ("active", "trialing", "past_due")


class PlanService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_public(self) -> list[tuple[SubscriptionPlan, list[PlanPrice]]]:
        plans = (
            (
                await self.db.execute(
                    select(SubscriptionPlan)
                    .where(SubscriptionPlan.is_active.is_(True))
                    .order_by(SubscriptionPlan.sort_order)
                )
            )
            .scalars()
            .all()
        )
        prices = (
            (
                await self.db.execute(
                    select(PlanPrice).where(PlanPrice.is_active.is_(True)).order_by(PlanPrice.amount_minor)
                )
            )
            .scalars()
            .all()
        )
        by_plan: dict[uuid.UUID, list[PlanPrice]] = {}
        for price in prices:
            by_plan.setdefault(price.plan_id, []).append(price)
        return [(p, by_plan.get(p.id, [])) for p in plans]

    async def for_user(
        self, user_id: uuid.UUID, now: datetime
    ) -> tuple[SubscriptionPlan, dict[str, object], str]:
        """The user's current plan and resolved entitlements. No live subscription means Free."""
        subscription = (
            await self.db.execute(
                select(Subscription).where(
                    Subscription.user_id == user_id, Subscription.status.in_(LIVE_STATUSES)
                )
            )
        ).scalar_one_or_none()
        code = "free"
        if subscription is not None:
            active = subscription.status != "past_due" or (
                subscription.grace_until is not None and subscription.grace_until > now
            )
            if active and (subscription.current_period_end is None or subscription.current_period_end > now):
                plan = await self.db.get(SubscriptionPlan, subscription.plan_id)
                if plan is not None:
                    code = plan.code
        plan = (
            await self.db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
        ).scalar_one()
        override = (
            await self.db.execute(
                select(UserEntitlementOverride)
                .where(UserEntitlementOverride.user_id == user_id)
                .where(
                    (UserEntitlementOverride.expires_at.is_(None))
                    | (UserEntitlementOverride.expires_at > now)
                )
                .order_by(UserEntitlementOverride.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        resolved = resolve_entitlements(plan.entitlements, override.entitlements if override else None)
        return plan, resolved, "plan+override" if override else "plan"
