"""AI operations: usage log and system settings

Revision ID: 0004_ai_ops
Revises: 0003_account_controls
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0004_ai_ops"
down_revision: str | None = "0003_account_controls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = sa.Uuid(as_uuid=True)
NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "ai_usage_logs",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("user_id", UUID),
        sa.Column("feature", sa.String(60), nullable=False),
        sa.Column("capability", sa.String(20), nullable=False, server_default="llm"),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("model", sa.String(120)),
        sa.Column("prompt_id", sa.String(80)),
        sa.Column("prompt_version", sa.Integer()),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("audio_seconds", sa.Integer()),
        sa.Column("characters", sa.Integer()),
        sa.Column("cost_micro_usd", sa.BigInteger()),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error_code", sa.String(60)),
        sa.Column("is_dev_fallback", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("request_id", sa.String(64)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.PrimaryKeyConstraint("id", name="pk_ai_usage_logs"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_ai_usage_logs_user_id_users", ondelete="SET NULL"
        ),
        sa.CheckConstraint(
            "status IN ('ok', 'error', 'rate_limited', 'timeout', 'refused', 'invalid_output', 'not_configured', 'quota_exhausted')",
            name="ck_ai_usage_logs_status_valid",
        ),
        sa.CheckConstraint(
            "input_tokens >= 0 AND output_tokens >= 0", name="ck_ai_usage_logs_tokens_non_negative"
        ),
    )
    op.create_index("ix_ai_usage_logs_created_at", "ai_usage_logs", ["created_at"])
    op.create_index("ix_ai_usage_logs_user_id_created_at", "ai_usage_logs", ["user_id", "created_at"])
    op.create_index(
        "ix_ai_usage_logs_provider_status_created_at", "ai_usage_logs", ["provider", "status", "created_at"]
    )

    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(80), nullable=False),
        sa.Column("value", pg.JSONB(), nullable=False),
        sa.Column("updated_by", UUID),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.PrimaryKeyConstraint("key", name="pk_system_settings"),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["users.id"], name="fk_system_settings_updated_by_users", ondelete="SET NULL"
        ),
    )


def downgrade() -> None:
    op.drop_table("system_settings")
    op.drop_table("ai_usage_logs")
