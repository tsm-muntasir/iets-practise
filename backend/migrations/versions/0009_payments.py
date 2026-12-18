"""Payments: the time of the last gateway event, the price a payment was for, one open manual payment per learner

Revision ID: 0009_payments
Revises: 0008_learning
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_payments"
down_revision: str | None = "0008_learning"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("subscriptions", sa.Column("last_event_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("payments", sa.Column("plan_price_id", sa.Uuid(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_payments_plan_price_id_plan_prices",
        "payments",
        "plan_prices",
        ["plan_price_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "uq_payments_one_open_manual_per_user",
        "payments",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("provider = 'manual' AND status IN ('pending', 'pending_review')"),
    )


def downgrade() -> None:
    op.drop_index("uq_payments_one_open_manual_per_user", table_name="payments")
    op.drop_constraint("fk_payments_plan_price_id_plan_prices", "payments", type_="foreignkey")
    op.drop_column("payments", "plan_price_id")
    op.drop_column("subscriptions", "last_event_at")
