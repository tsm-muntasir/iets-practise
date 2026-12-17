import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.tutor import FEEDBACK_MODES, LEVELS, MODE_IDS
from app.models.base import Base, created_at_col, in_list, uuid_pk

TUTOR_STATUSES = ("active", "ended", "abandoned")
TUTOR_REPORT_STATUSES = ("none", "pending", "processing", "ready", "failed")


class TutorSession(Base):
    """One conversation with the tutor. The words themselves are in conversation_messages."""

    __tablename__ = "tutor_sessions"
    __table_args__ = (
        CheckConstraint(in_list("mode", MODE_IDS), name="mode_valid"),
        CheckConstraint(in_list("level", LEVELS), name="level_valid"),
        CheckConstraint(in_list("feedback_mode", FEEDBACK_MODES), name="feedback_mode_valid"),
        CheckConstraint(in_list("accent", ("en-GB", "en-US")), name="accent_valid"),
        CheckConstraint(in_list("status", TUTOR_STATUSES), name="status_valid"),
        CheckConstraint(in_list("report_status", TUTOR_REPORT_STATUSES), name="report_status_valid"),
        CheckConstraint("user_turns >= 0 AND summarized_through >= 0", name="counters_non_negative"),
        Index("ix_tutor_sessions_user_id_started_at", "user_id", "started_at"),
        Index("ix_tutor_sessions_status_last_activity_at", "status", "last_activity_at"),
        Index("ix_tutor_sessions_report_status_report_updated_at", "report_status", "report_updated_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    mode: Mapped[str] = mapped_column(String(20), nullable=False)
    topic: Mapped[str | None] = mapped_column(String(120))
    level: Mapped[str] = mapped_column(String(2), nullable=False)
    feedback_mode: Mapped[str] = mapped_column(String(10), nullable=False)
    accent: Mapped[str] = mapped_column(String(5), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="active")
    # Older turns folded into a short summary, so a long conversation does not grow the prompt without limit.
    summary: Mapped[str | None] = mapped_column(Text)
    summarized_through: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    user_turns: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    report_status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="none")
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    report_error: Mapped[str | None] = mapped_column(String(60))
    report_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    report_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    started_at: Mapped[datetime] = created_at_col()
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (
        UniqueConstraint("tutor_session_id", "seq"),
        CheckConstraint(in_list("role", ("user", "assistant")), name="role_valid"),
        CheckConstraint("input_mode IS NULL OR input_mode IN ('voice', 'text')", name="input_mode_valid"),
        Index("ix_conversation_messages_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tutor_session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tutor_sessions.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    input_mode: Mapped[str | None] = mapped_column(String(5))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    # Corrections shown with this learner message (instant mode only), already checked against the words said.
    corrections: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=sql_text("'[]'::jsonb")
    )
    transcript_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("transcripts.id", ondelete="SET NULL"))
    provider: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = created_at_col()
