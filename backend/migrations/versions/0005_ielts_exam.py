"""IELTS exam: sessions, recordings, transcripts, question bank, tests, turns, evaluations, scores

Revision ID: 0005_ielts_exam
Revises: 0004_ai_ops
Create Date: 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0005_ielts_exam"
down_revision: str | None = "0004_ai_ops"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = sa.Uuid(as_uuid=True)
NOW = sa.text("now()")
GEN = sa.text("gen_random_uuid()")


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=NOW)


def _tstz(name: str, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _band(c: str) -> str:
    return f"{c} IS NULL OR ({c} >= 0 AND {c} <= 9 AND ({c} * 2) = floor({c} * 2))"


PHASES = "'created', 'part1', 'part2_prep', 'part2_speaking', 'part3', 'processing', 'completed', 'failed', 'abandoned'"
CRITERIA = "'fluency_coherence', 'lexical_resource', 'grammar_range_accuracy', 'pronunciation'"


def upgrade() -> None:
    op.create_table(
        "practice_sessions",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="active"),
        _ts("started_at"),
        _tstz("ended_at"),
        sa.Column("duration_seconds", sa.Integer()),
        sa.Column("speaking_seconds", sa.Integer()),
        sa.PrimaryKeyConstraint("id", name="pk_practice_sessions"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_practice_sessions_user_id_users", ondelete="CASCADE"
        ),
        sa.CheckConstraint(
            "kind IN ('ielts_mock', 'tutor', 'pronunciation', 'grammar', 'vocabulary', 'daily_challenge')",
            name="ck_practice_sessions_kind_valid",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'completed', 'abandoned', 'failed')",
            name="ck_practice_sessions_status_valid",
        ),
    )
    op.create_index("ix_practice_sessions_user_id_started_at", "practice_sessions", ["user_id", "started_at"])
    op.create_index(
        "ix_practice_sessions_user_id_kind_started_at", "practice_sessions", ["user_id", "kind", "started_at"]
    )

    op.create_table(
        "speaking_recordings",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("session_id", UUID),
        sa.Column("storage_key", sa.String(300)),
        sa.Column("mime_type", sa.String(60), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("source", sa.String(24), nullable=False, server_default="user_turn"),
        _tstz("retention_expires_at"),
        _tstz("deleted_at"),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_speaking_recordings"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_speaking_recordings_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["practice_sessions.id"],
            name="fk_speaking_recordings_session_id_practice_sessions",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("storage_key", name="uq_speaking_recordings_storage_key"),
        sa.CheckConstraint(
            "size_bytes >= 0 AND duration_ms >= 0", name="ck_speaking_recordings_non_negative"
        ),
    )
    op.create_index(
        "ix_speaking_recordings_user_id_created_at", "speaking_recordings", ["user_id", "created_at"]
    )
    op.create_index("ix_speaking_recordings_session_id", "speaking_recordings", ["session_id"])

    op.create_table(
        "transcripts",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("recording_id", UUID),
        sa.Column("session_id", UUID),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("words", pg.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("language", sa.String(20), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("model", sa.String(80), nullable=False),
        sa.Column("mean_confidence", sa.Numeric(4, 3)),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_transcripts"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_transcripts_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["speaking_recordings.id"],
            name="fk_transcripts_recording_id_speaking_recordings",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["practice_sessions.id"],
            name="fk_transcripts_session_id_practice_sessions",
            ondelete="SET NULL",
        ),
    )
    op.create_index("ix_transcripts_user_id_created_at", "transcripts", ["user_id", "created_at"])
    op.create_index("ix_transcripts_recording_id", "transcripts", ["recording_id"])

    op.create_table(
        "ielts_questions",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("part", sa.Integer(), nullable=False),
        sa.Column("topic", sa.String(60), nullable=False),
        sa.Column("text", sa.String(400), nullable=False),
        sa.Column("text_key", sa.String(400), nullable=False),
        sa.Column("difficulty", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("status", sa.String(12), nullable=False, server_default="published"),
        sa.Column("source", sa.String(12), nullable=False, server_default="seed"),
        sa.Column("created_by", UUID),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_ielts_questions"),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name="fk_ielts_questions_created_by_users", ondelete="SET NULL"
        ),
        sa.UniqueConstraint("part", "text_key", name="uq_ielts_questions_part_text_key"),
        sa.CheckConstraint("part IN (1, 3)", name="ck_ielts_questions_part_valid"),
        sa.CheckConstraint("difficulty BETWEEN 1 AND 5", name="ck_ielts_questions_difficulty_range"),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'archived')", name="ck_ielts_questions_status_valid"
        ),
    )
    op.create_index("ix_ielts_questions_part_topic_status", "ielts_questions", ["part", "topic", "status"])

    op.create_table(
        "cue_cards",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("topic", sa.String(60), nullable=False),
        sa.Column("prompt", sa.String(300), nullable=False),
        sa.Column("bullet_points", pg.JSONB(), nullable=False),
        sa.Column("closing_prompt", sa.String(300), nullable=False),
        sa.Column("difficulty", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("status", sa.String(12), nullable=False, server_default="published"),
        sa.Column("source", sa.String(12), nullable=False, server_default="seed"),
        sa.Column("created_by", UUID),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_cue_cards"),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name="fk_cue_cards_created_by_users", ondelete="SET NULL"
        ),
        sa.UniqueConstraint("prompt", name="uq_cue_cards_prompt"),
        sa.CheckConstraint("difficulty BETWEEN 1 AND 5", name="ck_cue_cards_difficulty_range"),
        sa.CheckConstraint("status IN ('draft', 'published', 'archived')", name="ck_cue_cards_status_valid"),
    )
    op.create_index("ix_cue_cards_status_topic", "cue_cards", ["status", "topic"])

    op.create_table(
        "cue_card_questions",
        sa.Column("cue_card_id", UUID, nullable=False),
        sa.Column("question_id", UUID, nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("cue_card_id", "question_id", name="pk_cue_card_questions"),
        sa.ForeignKeyConstraint(
            ["cue_card_id"],
            ["cue_cards.id"],
            name="fk_cue_card_questions_cue_card_id_cue_cards",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["ielts_questions.id"],
            name="fk_cue_card_questions_question_id_ielts_questions",
            ondelete="CASCADE",
        ),
    )

    op.create_table(
        "ielts_mock_tests",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("session_id", UUID, nullable=False),
        sa.Column("module", sa.String(10), nullable=False),
        sa.Column("accent", sa.String(5), nullable=False),
        sa.Column("phase", sa.String(16), nullable=False),
        _tstz("phase_started_at"),
        _tstz("phase_deadline_at"),
        _tstz("last_activity_at", nullable=False),
        sa.Column("part1_done", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("part3_done", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cue_card_id", UUID),
        sa.Column("prep_notes", sa.Text()),
        sa.Column("plan", pg.JSONB(), nullable=False),
        sa.Column("config", pg.JSONB(), nullable=False),
        sa.Column("report_status", sa.String(12), nullable=False, server_default="pending"),
        sa.Column("report_error", sa.String(60)),
        _tstz("report_updated_at"),
        sa.Column("report_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quota_charged", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        _ts("started_at"),
        _tstz("completed_at"),
        sa.PrimaryKeyConstraint("id", name="pk_ielts_mock_tests"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_ielts_mock_tests_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["practice_sessions.id"],
            name="fk_ielts_mock_tests_session_id_practice_sessions",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["cue_card_id"],
            ["cue_cards.id"],
            name="fk_ielts_mock_tests_cue_card_id_cue_cards",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("session_id", name="uq_ielts_mock_tests_session_id"),
        sa.CheckConstraint("module IN ('academic', 'general')", name="ck_ielts_mock_tests_module_valid"),
        sa.CheckConstraint("accent IN ('en-GB', 'en-US')", name="ck_ielts_mock_tests_accent_valid"),
        sa.CheckConstraint(f"phase IN ({PHASES})", name="ck_ielts_mock_tests_phase_valid"),
        sa.CheckConstraint(
            "report_status IN ('pending', 'processing', 'ready', 'failed')",
            name="ck_ielts_mock_tests_report_status_valid",
        ),
    )
    op.create_index("ix_ielts_mock_tests_user_id_started_at", "ielts_mock_tests", ["user_id", "started_at"])
    op.create_index(
        "ix_ielts_mock_tests_phase_last_activity_at", "ielts_mock_tests", ["phase", "last_activity_at"]
    )
    op.create_index(
        "uq_ielts_mock_tests_one_active_per_user",
        "ielts_mock_tests",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("phase IN ('created', 'part1', 'part2_prep', 'part2_speaking', 'part3')"),
    )

    op.create_table(
        "ielts_test_turns",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("test_id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("part", sa.Integer(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("question_text", sa.String(600), nullable=False),
        sa.Column("question_id", UUID),
        sa.Column("status", sa.String(10), nullable=False, server_default="asked"),
        _tstz("asked_at", nullable=False),
        _tstz("accept_until", nullable=False),
        _tstz("answered_at"),
        sa.Column("recording_id", UUID),
        sa.Column("transcript_id", UUID),
        sa.Column("flags", pg.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_ielts_test_turns"),
        sa.ForeignKeyConstraint(
            ["test_id"],
            ["ielts_mock_tests.id"],
            name="fk_ielts_test_turns_test_id_ielts_mock_tests",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_ielts_test_turns_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["ielts_questions.id"],
            name="fk_ielts_test_turns_question_id_ielts_questions",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["recording_id"],
            ["speaking_recordings.id"],
            name="fk_ielts_test_turns_recording_id_speaking_recordings",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["transcript_id"],
            ["transcripts.id"],
            name="fk_ielts_test_turns_transcript_id_transcripts",
            ondelete="SET NULL",
        ),
        sa.UniqueConstraint("test_id", "seq", name="uq_ielts_test_turns_test_id_seq"),
        sa.CheckConstraint("part IN (1, 2, 3)", name="ck_ielts_test_turns_part_valid"),
        sa.CheckConstraint(
            "status IN ('asked', 'answered', 'skipped')", name="ck_ielts_test_turns_status_valid"
        ),
    )
    op.create_index("ix_ielts_test_turns_user_id", "ielts_test_turns", ["user_id"])

    op.create_table(
        "speaking_evaluations",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("session_id", UUID),
        sa.Column("test_id", UUID),
        sa.Column("kind", sa.String(20), nullable=False, server_default="ielts_mock"),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("rubric_version", sa.String(40), nullable=False),
        sa.Column("scoring_method", sa.String(80), nullable=False),
        sa.Column("prompt_version", sa.String(40), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("model", sa.String(120), nullable=False),
        sa.Column("overall_band", sa.Numeric(2, 1)),
        sa.Column("overall_basis", sa.String(8), nullable=False),
        sa.Column("is_estimate", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("report", pg.JSONB(), nullable=False),
        sa.Column("signals", pg.JSONB(), nullable=False),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_speaking_evaluations"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_speaking_evaluations_user_id_users", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["practice_sessions.id"],
            name="fk_speaking_evaluations_session_id_practice_sessions",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["test_id"],
            ["ielts_mock_tests.id"],
            name="fk_speaking_evaluations_test_id_ielts_mock_tests",
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'ready', 'failed')", name="ck_speaking_evaluations_status_valid"
        ),
        sa.CheckConstraint(
            "overall_basis IN ('4_of_4', '3_of_4', '2_of_4', '1_of_4', '0_of_4')",
            name="ck_speaking_evaluations_basis_valid",
        ),
        sa.CheckConstraint("is_estimate", name="ck_speaking_evaluations_always_an_estimate"),
        sa.CheckConstraint(_band("overall_band"), name="ck_speaking_evaluations_overall_band_half_steps"),
    )
    op.create_index(
        "ix_speaking_evaluations_user_id_created_at", "speaking_evaluations", ["user_id", "created_at"]
    )
    op.create_index(
        "uq_speaking_evaluations_test_id",
        "speaking_evaluations",
        ["test_id"],
        unique=True,
        postgresql_where=sa.text("test_id IS NOT NULL"),
    )

    op.create_table(
        "skill_scores",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("evaluation_id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("criterion", sa.String(24), nullable=False),
        sa.Column("assessment_status", sa.String(12), nullable=False),
        sa.Column("band", sa.Numeric(2, 1)),
        sa.Column("method", sa.String(80), nullable=False),
        sa.Column("rubric_version", sa.String(40), nullable=False),
        sa.Column("scoring_method", sa.String(80), nullable=False),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_skill_scores"),
        sa.ForeignKeyConstraint(
            ["evaluation_id"],
            ["speaking_evaluations.id"],
            name="fk_skill_scores_evaluation_id_speaking_evaluations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_skill_scores_user_id_users", ondelete="CASCADE"
        ),
        sa.UniqueConstraint("evaluation_id", "criterion", name="uq_skill_scores_evaluation_id_criterion"),
        sa.CheckConstraint(f"criterion IN ({CRITERIA})", name="ck_skill_scores_criterion_valid"),
        sa.CheckConstraint(
            "assessment_status IN ('assessed', 'not_assessed')",
            name="ck_skill_scores_assessment_status_valid",
        ),
        sa.CheckConstraint(_band("band"), name="ck_skill_scores_band_half_steps"),
        sa.CheckConstraint(
            "(assessment_status = 'assessed' AND band IS NOT NULL) OR (assessment_status = 'not_assessed' AND band IS NULL)",
            name="ck_skill_scores_band_matches_status",
        ),
    )
    op.create_index(
        "ix_skill_scores_user_id_criterion_created_at", "skill_scores", ["user_id", "criterion", "created_at"]
    )


def downgrade() -> None:
    for table in (
        "skill_scores",
        "speaking_evaluations",
        "ielts_test_turns",
        "ielts_mock_tests",
        "cue_card_questions",
        "cue_cards",
        "ielts_questions",
        "transcripts",
        "speaking_recordings",
        "practice_sessions",
    ):
        op.drop_table(table)
