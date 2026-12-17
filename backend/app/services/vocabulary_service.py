"""The vocabulary notebook: saving words, reviewing them on a schedule, and quizzes.

Scheduling is SM-2 (`app/core/srs.py`). Every review is recorded, so the schedule can be audited.
Definitions the model writes are AI-generated and labelled as such. A learner can always write their own.
"""

import random
import uuid
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai import learning as learning_ai
from app.ai.gateway import AIGateway
from app.core.errors import AppError, Conflict, NotFound
from app.core.grammar import sentence_key
from app.core.srs import CardState, due_at, next_state, status_for
from app.core.tutor import effective_level
from app.models.identity import UserProfile
from app.models.learning import UserVocabulary, VocabularyReview
from app.services.activity import record_activity
from app.services.plan_service import PlanService
from app.services.quota_service import utcnow

MAX_WORD_CHARS = 80
REVIEW_BATCH = 20
QUIZ_QUESTIONS = 5
QUIZ_OPTIONS = 4


class VocabularyService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        gateway: AIGateway | None,
        clock: Callable[[], datetime] = utcnow,
        rng: random.Random | None = None,
    ) -> None:
        self.db, self.factory, self.gateway, self.clock = db, session_factory, gateway, clock
        self.rng = rng or random.Random()  # noqa: S311  (quiz variety, not security)

    @staticmethod
    def _view(v: UserVocabulary) -> dict[str, Any]:
        return {
            "id": str(v.id),
            "word": v.word,
            "definition": v.definition,
            "example": v.example,
            "source": v.source,
            "status": v.status,
            "interval_days": v.interval_days,
            "repetitions": v.repetitions,
            "lapses": v.lapses,
            "due_at": v.due_at,
            "last_reviewed_at": v.last_reviewed_at,
            "created_at": v.created_at,
        }

    async def _owned(self, user_id: uuid.UUID, item_id: uuid.UUID, *, lock: bool = False) -> UserVocabulary:
        stmt = select(UserVocabulary).where(UserVocabulary.id == item_id, UserVocabulary.user_id == user_id)
        if lock:
            stmt = stmt.with_for_update()
        row = (await self.db.execute(stmt)).scalar_one_or_none()
        if row is None:
            raise NotFound("That word was not found.", code="word_not_found")
        return row

    # ---- the notebook -----------------------------------------------------------------------------
    async def add(
        self, user_id: uuid.UUID, *, word: str, definition: str | None, example: str | None, source: str
    ) -> dict[str, Any]:
        clean = " ".join(word.split())
        if not clean or len(clean) > MAX_WORD_CHARS:
            raise AppError(
                f"A word or phrase must be 1 to {MAX_WORD_CHARS} characters.",
                code="invalid_word",
                status_code=422,
            )
        key = sentence_key(clean)
        if not key:
            raise AppError("That does not look like a word.", code="invalid_word", status_code=422)
        now = self.clock()
        resolved = await PlanService(self.db).resolve(user_id, now)
        limit = int(resolved.entitlements["vocabulary_notebook_limit"])
        count = (
            await self.db.execute(
                select(func.count()).select_from(UserVocabulary).where(UserVocabulary.user_id == user_id)
            )
        ).scalar_one()
        if count >= limit:
            raise Conflict(
                "Your notebook is full. Delete a word to add another.",
                code="notebook_full",
                details={"limit": limit},
            )
        item = UserVocabulary(
            user_id=user_id,
            word=clean,
            word_key=key[:80],
            definition=(definition or "").strip() or None,
            example=(example or "").strip() or None,
            source=source,
            status="new",
            ease=Decimal("2.50"),
            due_at=now,
        )
        self.db.add(item)
        try:
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise Conflict("That word is already in your notebook.", code="word_exists") from None
        return self._view(item)

    async def list_items(
        self, user_id: uuid.UUID, *, status: str | None = None, limit: int = 200
    ) -> dict[str, Any]:
        stmt = select(UserVocabulary).where(UserVocabulary.user_id == user_id)
        if status:
            stmt = stmt.where(UserVocabulary.status == status)
        rows = (
            (await self.db.execute(stmt.order_by(UserVocabulary.created_at.desc()).limit(limit)))
            .scalars()
            .all()
        )
        now = self.clock()
        due = (
            await self.db.execute(
                select(func.count())
                .select_from(UserVocabulary)
                .where(UserVocabulary.user_id == user_id, UserVocabulary.due_at <= now)
            )
        ).scalar_one()
        status_rows = (
            await self.db.execute(
                select(UserVocabulary.status, func.count())
                .where(UserVocabulary.user_id == user_id)
                .group_by(UserVocabulary.status)
            )
        ).all()
        counts: dict[str, int] = {str(status): int(n) for status, n in status_rows}
        return {
            "items": [self._view(r) for r in rows],
            "due": int(due),
            "counts": {s: int(counts.get(s, 0)) for s in ("new", "learning", "learned")},
        }

    async def update(
        self, user_id: uuid.UUID, item_id: uuid.UUID, *, definition: str | None, example: str | None
    ) -> dict[str, Any]:
        item = await self._owned(user_id, item_id)
        item.definition = (definition or "").strip() or None
        item.example = (example or "").strip() or None
        await self.db.commit()
        return self._view(item)

    async def delete(self, user_id: uuid.UUID, item_id: uuid.UUID) -> None:
        item = await self._owned(user_id, item_id)
        await self.db.delete(item)
        await self.db.commit()

    # ---- reviewing --------------------------------------------------------------------------------
    async def due(self, user_id: uuid.UUID, limit: int = REVIEW_BATCH) -> dict[str, Any]:
        now = self.clock()
        rows = (
            (
                await self.db.execute(
                    select(UserVocabulary)
                    .where(UserVocabulary.user_id == user_id, UserVocabulary.due_at <= now)
                    .order_by(UserVocabulary.due_at)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        total = (
            await self.db.execute(
                select(func.count())
                .select_from(UserVocabulary)
                .where(UserVocabulary.user_id == user_id, UserVocabulary.due_at <= now)
            )
        ).scalar_one()
        return {"items": [self._view(r) for r in rows], "total_due": int(total)}

    async def review(self, user_id: uuid.UUID, item_id: uuid.UUID, quality: int) -> dict[str, Any]:
        if not 0 <= quality <= 5:
            raise AppError("Quality must be from 0 to 5.", code="invalid_quality", status_code=422)
        now = self.clock()
        item = await self._owned(user_id, item_id, lock=True)
        before = CardState(float(item.ease), item.interval_days, item.repetitions, item.lapses)
        after = next_state(before, quality)
        item.ease = Decimal(str(after.ease))
        item.interval_days, item.repetitions, item.lapses = (
            after.interval_days,
            after.repetitions,
            after.lapses,
        )
        item.status = status_for(after)
        item.due_at = due_at(now, after)
        item.last_reviewed_at = now
        self.db.add(
            VocabularyReview(
                vocabulary_id=item.id,
                user_id=user_id,
                quality=quality,
                interval_before=before.interval_days,
                interval_after=after.interval_days,
                reviewed_at=now,
            )
        )
        await self.db.commit()
        await record_activity(self.factory, user_id, "vocabulary_review", now)
        return self._view(item)

    # ---- quiz -------------------------------------------------------------------------------------
    async def quiz(self, user_id: uuid.UUID) -> dict[str, Any]:
        """Match each word to its meaning, using the learner's own words (at least four with meanings)."""
        rows = (
            (
                await self.db.execute(
                    select(UserVocabulary)
                    .where(UserVocabulary.user_id == user_id, UserVocabulary.definition.is_not(None))
                    .order_by(UserVocabulary.id)
                )
            )
            .scalars()
            .all()
        )
        if len(rows) < QUIZ_OPTIONS:
            raise Conflict(
                f"Add at least {QUIZ_OPTIONS} words with meanings to take a quiz.",
                code="not_enough_words",
                details={"have": len(rows), "need": QUIZ_OPTIONS},
            )
        chosen = self.rng.sample(rows, min(QUIZ_QUESTIONS, len(rows)))
        questions = []
        for item in chosen:
            others = self.rng.sample([r for r in rows if r.id != item.id], QUIZ_OPTIONS - 1)
            options = [item, *others]
            self.rng.shuffle(options)
            questions.append(
                {
                    "item_id": str(item.id),
                    "word": item.word,
                    "options": [{"id": str(o.id), "text": o.definition} for o in options],
                }
            )
        return {"questions": questions}

    async def answer_quiz(
        self, user_id: uuid.UUID, item_id: uuid.UUID, chosen_id: uuid.UUID
    ) -> dict[str, Any]:
        item = await self._owned(user_id, item_id)
        await self._owned(user_id, chosen_id)  # the chosen definition must also be the learner's own
        await record_activity(self.factory, user_id, "vocabulary_review", self.clock())
        return {"correct": item.id == chosen_id, "correct_definition": item.definition}

    # ---- a suggested meaning ---------------------------------------------------------------------
    async def suggest(self, user_id: uuid.UUID, word: str) -> dict[str, Any]:
        if self.gateway is None or not self.gateway.configured:
            raise AppError(
                "Suggested meanings are not available yet. You can write your own.",
                code="suggest_unavailable",
                status_code=503,
            )
        clean = " ".join(word.split())
        if not clean or len(clean) > MAX_WORD_CHARS:
            raise AppError(
                f"A word or phrase must be 1 to {MAX_WORD_CHARS} characters.",
                code="invalid_word",
                status_code=422,
            )
        level = effective_level(
            (
                await self.db.execute(select(UserProfile.current_level).where(UserProfile.user_id == user_id))
            ).scalar_one_or_none()
        )
        await self.db.commit()
        entry = await learning_ai.define_word(
            self.gateway, user_id=user_id, level=level, word=clean, source_id=f"vocab:{uuid.uuid4().hex}"
        )
        if not entry.is_english_word or not entry.definition.strip():
            raise AppError(
                "That does not look like an English word or phrase.", code="not_a_word", status_code=422
            )
        return {
            "word": clean,
            "definition": entry.definition.strip(),
            "example": entry.example.strip(),
            "ai_generated": True,
        }
