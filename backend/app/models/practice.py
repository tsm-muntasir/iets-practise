import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, created_at_col, in_list, updated_at_col, uuid_pk

SESSION_KINDS = ("ielts_mock", "tutor", "pronunciation", "grammar", "vocabulary", "daily_challenge")
SESSION_STATUSES = ("active", "completed", "abandoned", "failed")
TEST_PHASES = (
    "created",
    "part1",
    "part2_prep",
    "part2_speaking",
    "part3",
    "processing",
    "completed",
    "failed",
    "abandoned",
)
REPORT_STATUSES = ("pending", "processing", "ready", "failed")
CRITERIA = ("fluency_coherence", "lexical_resource", "grammar_range_accuracy", "pronunciation")
BAND_CHECK = "{c} IS NULL OR ({c} >= 0 AND {c} <= 9 AND ({c} * 2) = floor({c} * 2))"


class PracticeSession(Base):
    __tablename__ = "practice_sessions"
    __table_args__ = (
        CheckConstraint(in_list("kind", SESSION_KINDS), name="kind_valid"),
        CheckConstraint(in_list("status", SESSION_STATUSES), name="status_valid"),
        Index("ix_practice_sessions_user_id_started_at", "user_id", "started_at"),
        Index("ix_practice_sessions_user_id_kind_started_at", "user_id", "kind", "started_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, server_default="active")
    started_at: Mapped[datetime] = created_at_col()
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    speaking_seconds: Mapped[int | None] = mapped_column(Integer)


class SpeakingRecording(Base):
    """Metadata for one stored audio file. When only the audio is deleted, the row stays as a tombstone."""

    __tablename__ = "speaking_recordings"
    __table_args__ = (
        CheckConstraint("size_bytes >= 0 AND duration_ms >= 0", name="non_negative"),
        Index("ix_speaking_recordings_user_id_created_at", "user_id", "created_at"),
        Index("ix_speaking_recordings_session_id", "session_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="SET NULL")
    )
    storage_key: Mapped[str | None] = mapped_column(String(300), unique=True)
    mime_type: Mapped[str] = mapped_column(String(60), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False, server_default="user_turn")
    retention_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_col()


class Transcript(Base):
    __tablename__ = "transcripts"
    __table_args__ = (
        Index("ix_transcripts_user_id_created_at", "user_id", "created_at"),
        Index("ix_transcripts_recording_id", "recording_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    recording_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("speaking_recordings.id", ondelete="SET NULL")
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="SET NULL")
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    words: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=sql_text("'[]'::jsonb")
    )
    language: Mapped[str] = mapped_column(String(20), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    mean_confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    created_at: Mapped[datetime] = created_at_col()


class IeltsQuestion(Base):
    """Part 1 and Part 3 question bank. Managed by admins from Phase 9. Seeded in migration 0006."""

    __tablename__ = "ielts_questions"
    __table_args__ = (
        CheckConstraint("part IN (1, 3)", name="part_valid"),
        CheckConstraint("difficulty BETWEEN 1 AND 5", name="difficulty_range"),
        CheckConstraint(in_list("status", ("draft", "published", "archived")), name="status_valid"),
        UniqueConstraint("part", "text_key"),
        Index("ix_ielts_questions_part_topic_status", "part", "topic", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    part: Mapped[int] = mapped_column(Integer, nullable=False)
    topic: Mapped[str] = mapped_column(String(60), nullable=False)
    text: Mapped[str] = mapped_column(String(400), nullable=False)
    text_key: Mapped[str] = mapped_column(String(400), nullable=False)  # lower-case text, blocks duplicates
    difficulty: Mapped[int] = mapped_column(Integer, nullable=False, server_default="2")
    status: Mapped[str] = mapped_column(String(12), nullable=False, server_default="published")
    source: Mapped[str] = mapped_column(String(12), nullable=False, server_default="seed")
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class CueCard(Base):
    __tablename__ = "cue_cards"
    __table_args__ = (
        CheckConstraint("difficulty BETWEEN 1 AND 5", name="difficulty_range"),
        CheckConstraint(in_list("status", ("draft", "published", "archived")), name="status_valid"),
        UniqueConstraint("prompt"),
        Index("ix_cue_cards_status_topic", "status", "topic"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    topic: Mapped[str] = mapped_column(String(60), nullable=False)
    prompt: Mapped[str] = mapped_column(String(300), nullable=False)
    bullet_points: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    closing_prompt: Mapped[str] = mapped_column(String(300), nullable=False)
    difficulty: Mapped[int] = mapped_column(Integer, nullable=False, server_default="2")
    status: Mapped[str] = mapped_column(String(12), nullable=False, server_default="published")
    source: Mapped[str] = mapped_column(String(12), nullable=False, server_default="seed")
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class CueCardQuestion(Base):
    """Part 3 questions that follow a given cue card."""

    __tablename__ = "cue_card_questions"

    cue_card_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cue_cards.id", ondelete="CASCADE"), primary_key=True
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ielts_questions.id", ondelete="CASCADE"), primary_key=True
    )
    # Part 3 is asked in this order, from concrete towards abstract.
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")


class IeltsMockTest(Base):
    __tablename__ = "ielts_mock_tests"
    __table_args__ = (
        CheckConstraint(in_list("module", ("academic", "general")), name="module_valid"),
        CheckConstraint(in_list("accent", ("en-GB", "en-US")), name="accent_valid"),
        CheckConstraint(in_list("phase", TEST_PHASES), name="phase_valid"),
        CheckConstraint(in_list("report_status", REPORT_STATUSES), name="report_status_valid"),
        Index("ix_ielts_mock_tests_user_id_started_at", "user_id", "started_at"),
        Index("ix_ielts_mock_tests_phase_last_activity_at", "phase", "last_activity_at"),
        # One test at a time per learner, enforced by the database so two quick requests cannot make two.
        Index(
            "uq_ielts_mock_tests_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=sql_text(
                "phase IN ('created', 'part1', 'part2_prep', 'part2_speaking', 'part3')"
            ),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    module: Mapped[str] = mapped_column(String(10), nullable=False)
    accent: Mapped[str] = mapped_column(String(5), nullable=False)
    phase: Mapped[str] = mapped_column(String(16), nullable=False)
    phase_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    phase_deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_activity_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    part1_done: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    part3_done: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    cue_card_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cue_cards.id", ondelete="SET NULL"))
    prep_notes: Mapped[str | None] = mapped_column(Text)
    # Which questions will be asked, in order. Stays on the server: the learner must not see future questions.
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False
    )  # the exam rules in force for this test
    report_status: Mapped[str] = mapped_column(String(12), nullable=False, server_default="pending")
    report_error: Mapped[str | None] = mapped_column(String(60))
    report_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    report_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    quota_charged: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=sql_text("false"))
    started_at: Mapped[datetime] = created_at_col()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IeltsTestTurn(Base):
    __tablename__ = "ielts_test_turns"
    __table_args__ = (
        UniqueConstraint("test_id", "seq"),
        CheckConstraint("part IN (1, 2, 3)", name="part_valid"),
        CheckConstraint(in_list("status", ("asked", "answered", "skipped")), name="status_valid"),
        Index("ix_ielts_test_turns_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    test_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ielts_mock_tests.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    part: Mapped[int] = mapped_column(Integer, nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    question_text: Mapped[str] = mapped_column(
        String(600), nullable=False
    )  # snapshot, so edits never rewrite history
    question_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ielts_questions.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="asked")
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accept_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recording_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("speaking_recordings.id", ondelete="SET NULL")
    )
    transcript_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("transcripts.id", ondelete="SET NULL"))
    flags: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=sql_text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = created_at_col()


class SpeakingEvaluation(Base):
    __tablename__ = "speaking_evaluations"
    __table_args__ = (
        CheckConstraint(in_list("status", ("pending", "ready", "failed")), name="status_valid"),
        CheckConstraint(
            in_list("overall_basis", ("4_of_4", "3_of_4", "2_of_4", "1_of_4", "0_of_4")), name="basis_valid"
        ),
        CheckConstraint("is_estimate", name="always_an_estimate"),
        CheckConstraint(BAND_CHECK.format(c="overall_band"), name="overall_band_half_steps"),
        Index("ix_speaking_evaluations_user_id_created_at", "user_id", "created_at"),
        Index(
            "uq_speaking_evaluations_test_id",
            "test_id",
            unique=True,
            postgresql_where=sql_text("test_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="SET NULL")
    )
    test_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ielts_mock_tests.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20), nullable=False, server_default="ielts_mock")
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(40), nullable=False)
    scoring_method: Mapped[str] = mapped_column(String(80), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(40), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    overall_band: Mapped[Decimal | None] = mapped_column(Numeric(2, 1))
    overall_basis: Mapped[str] = mapped_column(String(8), nullable=False)
    is_estimate: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=sql_text("true"))
    report: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    signals: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = created_at_col()


class SkillScore(Base):
    __tablename__ = "skill_scores"
    __table_args__ = (
        UniqueConstraint("evaluation_id", "criterion"),
        CheckConstraint(in_list("criterion", CRITERIA), name="criterion_valid"),
        CheckConstraint(
            in_list("assessment_status", ("assessed", "not_assessed")), name="assessment_status_valid"
        ),
        CheckConstraint(BAND_CHECK.format(c="band"), name="band_half_steps"),
        # A criterion that was not assessed has no band, and an assessed one must have one.
        CheckConstraint(
            "(assessment_status = 'assessed' AND band IS NOT NULL) "
            "OR (assessment_status = 'not_assessed' AND band IS NULL)",
            name="band_matches_status",
        ),
        Index("ix_skill_scores_user_id_criterion_created_at", "user_id", "criterion", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    evaluation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("speaking_evaluations.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    criterion: Mapped[str] = mapped_column(String(24), nullable=False)
    assessment_status: Mapped[str] = mapped_column(String(12), nullable=False)
    band: Mapped[Decimal | None] = mapped_column(Numeric(2, 1))
    method: Mapped[str] = mapped_column(String(80), nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(40), nullable=False)
    scoring_method: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = created_at_col()
