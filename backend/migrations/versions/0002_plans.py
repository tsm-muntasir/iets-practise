"""plans and billing: tiers, prices, overrides, subscriptions, payments, webhooks, usage counters

Seeds Free, Pro and Premium with the provisional limits from docs/QUOTAS.md. Admins can edit
them later without a migration. Prices are not seeded (see docs/PAYMENTS.md): they are added
once the owner confirms them.

Revision ID: 0002_plans
Revises: 0001_identity
Create Date: 2026-12-15
"""

import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0002_plans"
down_revision: str | None = "0001_identity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = sa.Uuid(as_uuid=True)
NOW = sa.text("now()")
GEN_UUID = sa.text("gen_random_uuid()")


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=NOW)


def upgrade() -> None:
    op.create_table(
        "subscription_plans",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("entitlements", pg.JSONB(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_subscription_plans"),
        sa.UniqueConstraint("code", name="uq_subscription_plans_code"),
    )

    op.create_table(
        "plan_prices",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("plan_id", UUID, nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("interval", sa.String(10)),
        sa.Column("duration_days", sa.Integer()),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("provider_price_id", sa.String(120)),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_plan_prices"),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["subscription_plans.id"],
            name="fk_plan_prices_plan_id_subscription_plans",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("kind IN ('recurring', 'prepaid_pass')", name="ck_plan_prices_kind_valid"),
        sa.CheckConstraint(
            "(kind = 'recurring' AND interval IS NOT NULL AND duration_days IS NULL) OR "
            "(kind = 'prepaid_pass' AND duration_days IS NOT NULL AND interval IS NULL)",
            name="ck_plan_prices_kind_matches_fields",
        ),
        sa.CheckConstraint(
            "interval IS NULL OR interval IN ('month', 'year')", name="ck_plan_prices_interval_valid"
        ),
        sa.CheckConstraint("amount_minor >= 0", name="ck_plan_prices_amount_non_negative"),
    )
    op.create_index("ix_plan_prices_plan_id", "plan_prices", ["plan_id"])
    op.create_index(
        "uq_plan_prices_recurring",
        "plan_prices",
        ["plan_id", "provider", "interval", "currency"],
        unique=True,
        postgresql_where=sa.text("kind = 'recurring'"),
    )
    op.create_index(
        "uq_plan_prices_prepaid_pass",
        "plan_prices",
        ["plan_id", "provider", "duration_days", "currency"],
        unique=True,
        postgresql_where=sa.text("kind = 'prepaid_pass'"),
    )

    op.create_table(
        "user_entitlement_overrides",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("entitlements", pg.JSONB(), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("created_by", UUID),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_user_entitlement_overrides"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_user_entitlement_overrides_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name="fk_user_entitlement_overrides_created_by_users",
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_user_entitlement_overrides_user_id_expires_at",
        "user_entitlement_overrides",
        ["user_id", "expires_at"],
    )

    op.create_table(
        "subscriptions",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("user_id", UUID),
        sa.Column("plan_id", UUID, nullable=False),
        sa.Column("plan_price_id", UUID),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("provider_customer_id", sa.String(120)),
        sa.Column("provider_subscription_id", sa.String(120)),
        sa.Column("current_period_start", sa.DateTime(timezone=True)),
        sa.Column("current_period_end", sa.DateTime(timezone=True)),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("auto_renew", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("canceled_at", sa.DateTime(timezone=True)),
        sa.Column("grace_until", sa.DateTime(timezone=True)),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_subscriptions"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_subscriptions_user_id_users", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"], ["subscription_plans.id"], name="fk_subscriptions_plan_id_subscription_plans"
        ),
        sa.ForeignKeyConstraint(
            ["plan_price_id"],
            ["plan_prices.id"],
            name="fk_subscriptions_plan_price_id_plan_prices",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint(
            "provider", "provider_subscription_id", name="uq_subscriptions_provider_provider_subscription_id"
        ),
        sa.CheckConstraint(
            "status IN ('active', 'trialing', 'past_due', 'canceled', 'expired', 'incomplete')",
            name="ck_subscriptions_status_valid",
        ),
        sa.CheckConstraint(
            "provider IN ('stripe', 'manual', 'bd_gateway')", name="ck_subscriptions_provider_valid"
        ),
    )
    op.create_index(
        "ix_subscriptions_status_current_period_end", "subscriptions", ["status", "current_period_end"]
    )
    op.create_index(
        "uq_subscriptions_user_id_live",
        "subscriptions",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('active', 'trialing', 'past_due')"),
    )

    op.create_table(
        "payments",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("user_id", UUID),
        sa.Column("subscription_id", UUID),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("provider_payment_id", sa.String(120)),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("failure_reason", sa.String(300)),
        sa.Column("invoice_url", sa.String(500)),
        sa.Column("manual_reference", sa.String(120)),
        sa.Column("reviewed_by", UUID),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("review_note", sa.Text()),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_payments"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_payments_user_id_users", ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["subscription_id"],
            ["subscriptions.id"],
            name="fk_payments_subscription_id_subscriptions",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"], ["users.id"], name="fk_payments_reviewed_by_users", ondelete="SET NULL"
        ),
        sa.UniqueConstraint(
            "provider", "provider_payment_id", name="uq_payments_provider_provider_payment_id"
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'pending_review', 'succeeded', 'failed', 'refunded', 'rejected')",
            name="ck_payments_status_valid",
        ),
        sa.CheckConstraint("amount_minor >= 0", name="ck_payments_amount_non_negative"),
    )
    op.create_index("ix_payments_user_id_created_at", "payments", ["user_id", "created_at"])

    op.create_table(
        "webhook_events",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("event_id", sa.String(120), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("payload", pg.JSONB(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="received"),
        sa.Column("error", sa.Text()),
        _ts("received_at"),
        sa.Column("processed_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name="pk_webhook_events"),
        sa.UniqueConstraint("provider", "event_id", name="uq_webhook_events_provider_event_id"),
        sa.CheckConstraint(
            "status IN ('received', 'processed', 'failed')", name="ck_webhook_events_status_valid"
        ),
    )

    op.create_table(
        "usage_counters",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("feature_key", sa.String(40), nullable=False),
        sa.Column("period_key", sa.String(80), nullable=False),
        sa.Column("used", sa.BigInteger(), nullable=False, server_default="0"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_usage_counters"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_usage_counters_user_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint(
            "user_id", "feature_key", "period_key", name="uq_usage_counters_user_id_feature_key_period_key"
        ),
        sa.CheckConstraint("used >= 0", name="ck_usage_counters_used_non_negative"),
    )

    op.create_table(
        "usage_charges",
        sa.Column("id", UUID, server_default=GEN_UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("feature_key", sa.String(40), nullable=False),
        sa.Column("period_key", sa.String(80), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("source_type", sa.String(30), nullable=False),
        sa.Column("source_id", sa.String(64), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="charged"),
        _ts("created_at"),
        sa.Column("refunded_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id", name="pk_usage_charges"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_usage_charges_user_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint(
            "source_type",
            "source_id",
            "feature_key",
            name="uq_usage_charges_source_type_source_id_feature_key",
        ),
        sa.CheckConstraint("status IN ('charged', 'refunded')", name="ck_usage_charges_status_valid"),
        sa.CheckConstraint("amount >= 0", name="ck_usage_charges_amount_non_negative"),
    )
    op.create_index("ix_usage_charges_user_id_created_at", "usage_charges", ["user_id", "created_at"])

    _seed_plans()


# Frozen copy of the provisional limits in docs/QUOTAS.md. Later changes are made by admins or
# by a new migration, never by editing this one.
_BASE = {"max_concurrent_sessions": 1, "monthly_cost_ceiling_usd": None}
PLANS = [
    (
        "free",
        "Free",
        0,
        {
            **_BASE,
            "speaking_minutes_per_day": 10,
            "mock_tests_per_month": 1,
            "report_detail": "basic",
            "grammar_vocab_analysis": "basic",
            "pronunciation_lab": False,
            "analytics_level": "basic",
            "study_plan": False,
            "priority_processing": False,
            "history_days": 7,
            "vocabulary_notebook_limit": 100,
            "ai_text_requests_per_day": 30,
        },
    ),
    (
        "pro",
        "Pro",
        1,
        {
            **_BASE,
            "speaking_minutes_per_day": 45,
            "mock_tests_per_month": 8,
            "report_detail": "detailed",
            "grammar_vocab_analysis": "full",
            "pronunciation_lab": True,
            "analytics_level": "standard",
            "study_plan": False,
            "priority_processing": False,
            "history_days": None,
            "vocabulary_notebook_limit": 5000,
            "ai_text_requests_per_day": 200,
        },
    ),
    (
        "premium",
        "Premium",
        2,
        {
            **_BASE,
            "max_concurrent_sessions": 2,
            "speaking_minutes_per_day": 120,
            "mock_tests_per_month": 20,
            "report_detail": "detailed",
            "grammar_vocab_analysis": "full",
            "pronunciation_lab": True,
            "analytics_level": "advanced",
            "study_plan": True,
            "priority_processing": True,
            "history_days": None,
            "vocabulary_notebook_limit": 5000,
            "ai_text_requests_per_day": 600,
        },
    ),
]


def _seed_plans() -> None:
    plans = sa.table(
        "subscription_plans",
        sa.column("id", UUID),
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("entitlements", pg.JSONB),
        sa.column("sort_order", sa.Integer),
    )
    op.bulk_insert(
        plans,
        [
            {
                "id": uuid.uuid4(),
                "code": code,
                "name": name,
                "entitlements": json.loads(json.dumps(ent)),
                "sort_order": order,
            }
            for code, name, order, ent in PLANS
        ],
    )


def downgrade() -> None:
    for table in (
        "usage_charges",
        "usage_counters",
        "webhook_events",
        "payments",
        "subscriptions",
        "user_entitlement_overrides",
        "plan_prices",
        "subscription_plans",
    ):
        op.drop_table(table)
