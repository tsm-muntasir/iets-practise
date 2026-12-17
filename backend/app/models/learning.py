import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.grammar import CATEGORIES
from app.models.base import Base, created_at_col, in_list, updated_at_col, uuid_pk

VOCAB_SOURCES = ("manual", "ai", "tutor", "mock_test")
VOCAB_STATUSES = ("new", "learning", "learned")
GRAMMAR_SOURCES = ("tutor", "mock_test")
ACTIVITY_KINDS = ("vocabulary_review", "grammar_practice", "tutor", "mock_test")


class UserVocabulary(Base):
    """One word in a learner's notebook, with where it stands in the review schedule (SM-2)."""

    __tablename__ = "user_vocabulary"
    __table_args__ = (
        UniqueConstraint("user_id", "word_key"),
        CheckConstraint(in_list("source", VOCAB_SOURCES), name="source_valid"),
        CheckConstraint(in_list("status", VOCAB_STATUSES), name="status_valid"),
        CheckConstraint("ease >= 1.3", name="ease_floor"),
        CheckConstraint(
            "interval_days >= 0 AND repetitions >= 0 AND lapses >= 0", name="counters_non_negative"
        ),
        Index("ix_user_vocabulary_user_id_due_at", "user_id", "due_at"),
        Index("ix_user_vocabulary_user_id_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    word: Mapped[str] = mapped_column(String(80), nullable=False)
    word_key: Mapped[str] = mapped_column(String(80), nullable=False)  # lower case, blocks duplicates
    definition: Mapped[str | None] = mapped_column(String(400))
    example: Mapped[str | None] = mapped_column(String(300))
    source: Mapped[str] = mapped_column(String(10), nullable=False, server_default="manual")
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="new")
    ease: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False, server_default="2.50")
    interval_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    repetitions: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    lapses: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at_col()
    updated_at: Mapped[datetime] = updated_at_col()


class VocabularyReview(Base):
    """Every review, so the scheduler can be audited and growth can be charted later."""

    __tablename__ = "vocabulary_reviews"
    __table_args__ = (
        CheckConstraint("quality BETWEEN 0 AND 5", name="quality_range"),
        Index("ix_vocabulary_reviews_user_id_reviewed_at", "user_id", "reviewed_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    vocabulary_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user_vocabulary.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    quality: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    interval_before: Mapped[int] = mapped_column(Integer, nullable=False)
    interval_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class GrammarError(Base):
    """A mistake the learner made, quoted from their own words, filed under a category."""

    __tablename__ = "grammar_errors"
    __table_args__ = (
        UniqueConstraint("user_id", "source", "source_id", "said_key"),
        CheckConstraint(in_list("category", CATEGORIES), name="category_valid"),
        CheckConstraint(in_list("source", GRAMMAR_SOURCES), name="source_valid"),
        Index("ix_grammar_errors_user_id_category_created_at", "user_id", "category", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    said: Mapped[str] = mapped_column(String(300), nullable=False)
    said_key: Mapped[str] = mapped_column(String(300), nullable=False)
    better: Mapped[str] = mapped_column(String(300), nullable=False)
    explanation: Mapped[str] = mapped_column(String(300), nullable=False)
    source: Mapped[str] = mapped_column(String(10), nullable=False)
    source_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = created_at_col()


class GrammarExerciseSet(Base):
    """An exercise built from the learner's own mistakes. Answers stay on the server until it is handed in."""

    __tablename__ = "grammar_exercise_sets"
    __table_args__ = (
        CheckConstraint(in_list("category", CATEGORIES), name="category_valid"),
        Index("ix_grammar_exercise_sets_user_id_created_at", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    answers: Mapped[list[int] | None] = mapped_column(JSONB)
    score: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_at_col()
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PracticeActivity(Base):
    """How many times a learner did each kind of practice on each of their own calendar days."""

    __tablename__ = "practice_activity"
    __table_args__ = (
        UniqueConstraint("user_id", "day", "kind"),
        CheckConstraint(in_list("kind", ACTIVITY_KINDS), name="kind_valid"),
        CheckConstraint("count > 0", name="count_positive"),
        Index("ix_practice_activity_user_id_day", "user_id", "day"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=sql_text("1"))
