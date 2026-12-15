"""Reads plans and resolves what a user is entitled to."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.entitlements import resolve_entitlements
from app.models.ai_ops import SystemSetting
from app.models.billing import PlanPrice, Subscription, SubscriptionPlan, UserEntitlementOverride

LIVE_STATUSES = ("active", "trialing", "past_due")
GLOBAL_CAPS_KEY = "entitlement_caps"


@dataclass(frozen=True)
class ResolvedPlan:
    plan: SubscriptionPlan
    entitlements: dict[str, Any]
    source: str  # "plan" or "plan+override"
    # The subscription that is currently granting the plan, if any. Monthly quotas follow its billing period.
    subscription: Subscription | None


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

    async def resolve(self, user_id: uuid.UUID, now: datetime) -> ResolvedPlan:
        """Plan, then admin override, then global caps. No live subscription means Free."""
        subscription = (
            await self.db.execute(
                select(Subscription).where(
                    Subscription.user_id == user_id, Subscription.status.in_(LIVE_STATUSES)
                )
            )
        ).scalar_one_or_none()
        code, granting = "free", None
        if subscription is not None:
            in_grace = subscription.status != "past_due" or (
                subscription.grace_until is not None and subscription.grace_until > now
            )
            in_period = subscription.current_period_end is None or subscription.current_period_end > now
            if in_grace and in_period:
                granted = await self.db.get(SubscriptionPlan, subscription.plan_id)
                if granted is not None:
                    code, granting = granted.code, subscription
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
        caps_row = await self.db.get(SystemSetting, GLOBAL_CAPS_KEY)
        resolved = resolve_entitlements(
            plan.entitlements,
            override.entitlements if override else None,
            caps_row.value if caps_row else None,
        )
        return ResolvedPlan(plan, resolved, "plan+override" if override else "plan", granting)

    async def for_user(
        self, user_id: uuid.UUID, now: datetime
    ) -> tuple[SubscriptionPlan, dict[str, Any], str]:
        resolved = await self.resolve(user_id, now)
        return resolved.plan, resolved.entitlements, resolved.source
