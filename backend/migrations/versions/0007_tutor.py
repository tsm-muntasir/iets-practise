"""AI speaking tutor: sessions and conversation messages

Revision ID: 0007_tutor
Revises: 0006_seed_ielts_content
Create Date: 2026-12-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0007_tutor"
down_revision: str | None = "0006_seed_ielts_content"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = sa.Uuid(as_uuid=True)
NOW = sa.text("now()")
GEN = sa.text("gen_random_uuid()")

MODES = (
    "'casual', 'daily', 'academic', 'business', 'job_interview', 'ielts', 'travel', 'debate', 'storytelling'"
)


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=NOW)


def _tstz(name: str, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "tutor_sessions",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("session_id", UUID, nullable=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("topic", sa.String(120)),
        sa.Column("level", sa.String(2), nullable=False),
        sa.Column("feedback_mode", sa.String(10), nullable=False),
        sa.Column("accent", sa.String(5), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="active"),
        sa.Column("summary", sa.Text()),
        sa.Column("summarized_through", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("user_turns", sa.Integer(), nullable=False, server_default="0"),
        _tstz("last_activity_at", nullable=False),
        sa.Column("report_status", sa.String(10), nullable=False, server_default="none"),
        sa.Column("report", pg.JSONB()),
        sa.Column("report_error", sa.String(60)),
        _tstz("report_updated_at"),
        sa.Column("report_attempts", sa.Integer(), nullable=False, server_default="0"),
        _ts("started_at"),
        _tstz("ended_at"),
        sa.PrimaryKeyConstraint("id", name="pk_tutor_sessions"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_tutor_sessions_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["practice_sessions.id"],
            name="fk_tutor_sessions_session_id_practice_sessions",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("session_id", name="uq_tutor_sessions_session_id"),
        sa.CheckConstraint(f"mode IN ({MODES})", name="ck_tutor_sessions_mode_valid"),
        sa.CheckConstraint(
            "level IN ('A1', 'A2', 'B1', 'B2', 'C1', 'C2')", name="ck_tutor_sessions_level_valid"
        ),
        sa.CheckConstraint(
            "feedback_mode IN ('instant', 'natural')", name="ck_tutor_sessions_feedback_mode_valid"
        ),
        sa.CheckConstraint("accent IN ('en-GB', 'en-US')", name="ck_tutor_sessions_accent_valid"),
        sa.CheckConstraint(
            "status IN ('active', 'ended', 'abandoned')", name="ck_tutor_sessions_status_valid"
        ),
        sa.CheckConstraint(
            "report_status IN ('none', 'pending', 'processing', 'ready', 'failed')",
            name="ck_tutor_sessions_report_status_valid",
        ),
        sa.CheckConstraint(
            "user_turns >= 0 AND summarized_through >= 0", name="ck_tutor_sessions_counters_non_negative"
        ),
    )
    op.create_index("ix_tutor_sessions_user_id_started_at", "tutor_sessions", ["user_id", "started_at"])
    op.create_index(
        "ix_tutor_sessions_status_last_activity_at", "tutor_sessions", ["status", "last_activity_at"]
    )
    op.create_index(
        "ix_tutor_sessions_report_status_report_updated_at",
        "tutor_sessions",
        ["report_status", "report_updated_at"],
    )

    op.create_table(
        "conversation_messages",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("tutor_session_id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("input_mode", sa.String(5)),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("corrections", pg.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("transcript_id", UUID),
        sa.Column("provider", sa.String(40)),
        sa.Column("model", sa.String(120)),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_conversation_messages"),
        sa.ForeignKeyConstraint(
            ["tutor_session_id"],
            ["tutor_sessions.id"],
            name="fk_conversation_messages_tutor_session_id_tutor_sessions",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_conversation_messages_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["transcript_id"],
            ["transcripts.id"],
            name="fk_conversation_messages_transcript_id_transcripts",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("tutor_session_id", "seq", name="uq_conversation_messages_tutor_session_id_seq"),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_conversation_messages_role_valid"),
        sa.CheckConstraint(
            "input_mode IS NULL OR input_mode IN ('voice', 'text')",
            name="ck_conversation_messages_input_mode_valid",
        ),
    )
    op.create_index("ix_conversation_messages_user_id", "conversation_messages", ["user_id"])


def downgrade() -> None:
    op.drop_table("conversation_messages")
    op.drop_table("tutor_sessions")
