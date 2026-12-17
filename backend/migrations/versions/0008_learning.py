"""Learning modules: vocabulary notebook and reviews, grammar mistakes and exercises, practice activity

Revision ID: 0008_learning
Revises: 0007_tutor
Create Date: 2026-12-17
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0008_learning"
down_revision: str | None = "0007_tutor"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID = sa.Uuid(as_uuid=True)
NOW = sa.text("now()")
GEN = sa.text("gen_random_uuid()")
CATEGORIES = (
    "'subject_verb_agreement', 'tense', 'article', 'preposition', 'sentence_structure', "
    "'word_order', 'verb_form', 'complex_sentence', 'other'"
)


def _ts(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=NOW)


def _tstz(name: str, nullable: bool = True) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable)


def _user_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["user_id"], ["users.id"], name=f"fk_{table}_user_id_users", ondelete="CASCADE"
    )


def upgrade() -> None:
    op.create_table(
        "user_vocabulary",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("word", sa.String(80), nullable=False),
        sa.Column("word_key", sa.String(80), nullable=False),
        sa.Column("definition", sa.String(400)),
        sa.Column("example", sa.String(300)),
        sa.Column("source", sa.String(10), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(10), nullable=False, server_default="new"),
        sa.Column("ease", sa.Numeric(4, 2), nullable=False, server_default="2.50"),
        sa.Column("interval_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("repetitions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lapses", sa.Integer(), nullable=False, server_default="0"),
        _tstz("due_at", nullable=False),
        _tstz("last_reviewed_at"),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("id", name="pk_user_vocabulary"),
        _user_fk("user_vocabulary"),
        sa.UniqueConstraint("user_id", "word_key", name="uq_user_vocabulary_user_id_word_key"),
        sa.CheckConstraint(
            "source IN ('manual', 'ai', 'tutor', 'mock_test')", name="ck_user_vocabulary_source_valid"
        ),
        sa.CheckConstraint(
            "status IN ('new', 'learning', 'learned')", name="ck_user_vocabulary_status_valid"
        ),
        sa.CheckConstraint("ease >= 1.3", name="ck_user_vocabulary_ease_floor"),
        sa.CheckConstraint(
            "interval_days >= 0 AND repetitions >= 0 AND lapses >= 0",
            name="ck_user_vocabulary_counters_non_negative",
        ),
    )
    op.create_index("ix_user_vocabulary_user_id_due_at", "user_vocabulary", ["user_id", "due_at"])
    op.create_index("ix_user_vocabulary_user_id_status", "user_vocabulary", ["user_id", "status"])

    op.create_table(
        "vocabulary_reviews",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("vocabulary_id", UUID, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("quality", sa.SmallInteger(), nullable=False),
        sa.Column("interval_before", sa.Integer(), nullable=False),
        sa.Column("interval_after", sa.Integer(), nullable=False),
        _tstz("reviewed_at", nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_vocabulary_reviews"),
        sa.ForeignKeyConstraint(
            ["vocabulary_id"],
            ["user_vocabulary.id"],
            name="fk_vocabulary_reviews_vocabulary_id_user_vocabulary",
            ondelete="CASCADE",
        ),
        _user_fk("vocabulary_reviews"),
        sa.CheckConstraint("quality BETWEEN 0 AND 5", name="ck_vocabulary_reviews_quality_range"),
    )
    op.create_index(
        "ix_vocabulary_reviews_user_id_reviewed_at", "vocabulary_reviews", ["user_id", "reviewed_at"]
    )

    op.create_table(
        "grammar_errors",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("said", sa.String(300), nullable=False),
        sa.Column("said_key", sa.String(300), nullable=False),
        sa.Column("better", sa.String(300), nullable=False),
        sa.Column("explanation", sa.String(300), nullable=False),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("source_id", sa.String(64), nullable=False),
        _ts("created_at"),
        sa.PrimaryKeyConstraint("id", name="pk_grammar_errors"),
        _user_fk("grammar_errors"),
        sa.UniqueConstraint(
            "user_id",
            "source",
            "source_id",
            "said_key",
            name="uq_grammar_errors_user_id_source_source_id_said_key",
        ),
        sa.CheckConstraint(f"category IN ({CATEGORIES})", name="ck_grammar_errors_category_valid"),
        sa.CheckConstraint("source IN ('tutor', 'mock_test')", name="ck_grammar_errors_source_valid"),
    )
    op.create_index(
        "ix_grammar_errors_user_id_category_created_at",
        "grammar_errors",
        ["user_id", "category", "created_at"],
    )

    op.create_table(
        "grammar_exercise_sets",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("category", sa.String(30), nullable=False),
        sa.Column("items", pg.JSONB(), nullable=False),
        sa.Column("answers", pg.JSONB()),
        sa.Column("score", sa.Integer()),
        _ts("created_at"),
        _tstz("completed_at"),
        sa.PrimaryKeyConstraint("id", name="pk_grammar_exercise_sets"),
        _user_fk("grammar_exercise_sets"),
        sa.CheckConstraint(f"category IN ({CATEGORIES})", name="ck_grammar_exercise_sets_category_valid"),
    )
    op.create_index(
        "ix_grammar_exercise_sets_user_id_created_at", "grammar_exercise_sets", ["user_id", "created_at"]
    )

    op.create_table(
        "practice_activity",
        sa.Column("id", UUID, server_default=GEN, nullable=False),
        sa.Column("user_id", UUID, nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.PrimaryKeyConstraint("id", name="pk_practice_activity"),
        _user_fk("practice_activity"),
        sa.UniqueConstraint("user_id", "day", "kind", name="uq_practice_activity_user_id_day_kind"),
        sa.CheckConstraint(
            "kind IN ('vocabulary_review', 'grammar_practice', 'tutor', 'mock_test')",
            name="ck_practice_activity_kind_valid",
        ),
        sa.CheckConstraint("count > 0", name="ck_practice_activity_count_positive"),
    )
    op.create_index("ix_practice_activity_user_id_day", "practice_activity", ["user_id", "day"])


def downgrade() -> None:
    for table in (
        "practice_activity",
        "grammar_exercise_sets",
        "grammar_errors",
        "vocabulary_reviews",
        "user_vocabulary",
    ):
        op.drop_table(table)
