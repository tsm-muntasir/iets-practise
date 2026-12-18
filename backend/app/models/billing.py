import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created_at_col, in_list, updated_at_col, uuid_pk

SUBSCRIPTION_STATUSES = ("active", "trialing", "past_due", "canceled", "expired", "incomplete")
PAYMENT_STATUSES = ("pending", "pending_review", "succeeded", "failed", "refunded", "rejected")
PROVIDERS = ("stripe", "manual", "bd_gateway")


class SubscriptionPlan(Base):
    """A tier. Limits live in `entitlements` (validated by app.core.entitlements) and are admin-editable."""

    __tablename__ = "subscription_plans"

    id: Mapped[uuid.UUID] = uuid_pk()
    code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    entitlements: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class PlanPrice(Base):
    """Billing method and price for a tier. Kept separate so gateways can change without touching tiers."""

    __tablename__ = "plan_prices"
    __table_args__ = (
        CheckConstraint(in_list("kind", ("recurring", "prepaid_pass")), name="kind_valid"),
        CheckConstraint(
            "(kind = 'recurring' AND interval IS NOT NULL AND duration_days IS NULL) OR "
            "(kind = 'prepaid_pass' AND duration_days IS NOT NULL AND interval IS NULL)",
            name="kind_matches_fields",
        ),
        CheckConstraint("interval IS NULL OR interval IN ('month', 'year')", name="interval_valid"),
        CheckConstraint("amount_minor >= 0", name="amount_non_negative"),
        Index("ix_plan_prices_plan_id", "plan_id"),
        # interval and duration_days are nullable, so uniqueness is split per kind.
        Index(
            "uq_plan_prices_recurring",
            "plan_id",
            "provider",
            "interval",
            "currency",
            unique=True,
            postgresql_where=text("kind = 'recurring'"),
        ),
        Index(
            "uq_plan_prices_prepaid_pass",
            "plan_id",
            "provider",
            "duration_days",
            "currency",
            unique=True,
            postgresql_where=text("kind = 'prepaid_pass'"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subscription_plans.id", ondelete="CASCADE"), nullable=False
    )
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    interval: Mapped[str | None] = mapped_column(String(10))
    duration_days: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    provider_price_id: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = created_at_col()


class UserEntitlementOverride(Base):
    __tablename__ = "user_entitlement_overrides"
    __table_args__ = (Index("ix_user_entitlement_overrides_user_id_expires_at", "user_id", "expires_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    entitlements: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_col()


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        CheckConstraint(in_list("status", SUBSCRIPTION_STATUSES), name="status_valid"),
        CheckConstraint(in_list("provider", PROVIDERS), name="provider_valid"),
        UniqueConstraint("provider", "provider_subscription_id"),
        Index("ix_subscriptions_status_current_period_end", "status", "current_period_end"),
        # One live subscription per user. Defined in the migration as a partial unique index.
        Index(
            "uq_subscriptions_user_id_live",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('active', 'trialing', 'past_due')"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subscription_plans.id"), nullable=False)
    plan_price_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plan_prices.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_customer_id: Mapped[str | None] = mapped_column(String(120))
    provider_subscription_id: Mapped[str | None] = mapped_column(String(120))
    current_period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    auto_renew: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    grace_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the last gateway event that changed the status happened.
    # A late, older event cannot undo a newer one.
    last_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(in_list("status", PAYMENT_STATUSES), name="status_valid"),
        CheckConstraint("amount_minor >= 0", name="amount_non_negative"),
        UniqueConstraint("provider", "provider_payment_id"),
        Index("ix_payments_user_id_created_at", "user_id", "created_at"),
        # One manual payment at a time per learner: it limits what a bad actor can queue up for an admin.
        Index(
            "uq_payments_one_open_manual_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("provider = 'manual' AND status IN ('pending', 'pending_review')"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("subscriptions.id", ondelete="SET NULL")
    )
    plan_price_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plan_prices.id", ondelete="SET NULL"))
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_payment_id: Mapped[str | None] = mapped_column(String(120))
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    failure_reason: Mapped[str | None] = mapped_column(String(300))
    invoice_url: Mapped[str | None] = mapped_column(String(500))
    manual_reference: Mapped[str | None] = mapped_column(String(120))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_col()


class WebhookEvent(Base):
    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint("provider", "event_id"),
        CheckConstraint(in_list("status", ("received", "processed", "failed")), name="status_valid"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    event_id: Mapped[str] = mapped_column(String(120), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="received")
    error: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime] = created_at_col()
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UsageCounter(Base):
    """Quota source of truth. Reserved with an atomic conditional UPDATE (see docs/QUOTAS.md)."""

    __tablename__ = "usage_counters"
    __table_args__ = (
        UniqueConstraint("user_id", "feature_key", "period_key"),
        CheckConstraint("used >= 0", name="used_non_negative"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    feature_key: Mapped[str] = mapped_column(String(40), nullable=False)
    period_key: Mapped[str] = mapped_column(String(80), nullable=False)
    used: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    updated_at: Mapped[datetime] = updated_at_col()


class UsageCharge(Base):
    """One row per chargeable source, so retries cannot double-charge and refunds are traceable."""

    __tablename__ = "usage_charges"
    __table_args__ = (
        UniqueConstraint("source_type", "source_id", "feature_key"),
        CheckConstraint(in_list("status", ("charged", "refunded")), name="status_valid"),
        CheckConstraint("amount >= 0", name="amount_non_negative"),
        Index("ix_usage_charges_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    feature_key: Mapped[str] = mapped_column(String(40), nullable=False)
    period_key: Mapped[str] = mapped_column(String(80), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="charged")
    created_at: Mapped[datetime] = created_at_col()
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
