"""The grammar coach: the learner's own mistakes, grouped by kind, and exercises built from them.

Mistakes come from what the learner said in tutor conversations and mock tests, quoted word for word. The
coach never makes up a mistake: every one here was found in the learner's own speech or writing.
"""

import logging
import uuid
from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai import learning as learning_ai
from app.ai.gateway import AIGateway
from app.core.errors import AppError, Conflict, NotFound
from app.core.grammar import CATEGORIES, CATEGORY_LABELS, Mistake, normalise_category, sentence_key, summarise
from app.core.tutor import effective_level
from app.models.identity import UserProfile
from app.models.learning import GrammarError, GrammarExerciseSet
from app.services.activity import record_activity
from app.services.quota_service import utcnow

log = logging.getLogger(__name__)
RECENT_LIMIT = 1000
EXERCISE_EXAMPLES = 5


async def ingest_mistakes(
    factory: async_sessionmaker[AsyncSession],
    user_id: uuid.UUID,
    *,
    source: str,
    source_id: str,
    items: Sequence[tuple[str, str, str, str]],
) -> None:
    """Save mistakes as (category, said, better, explanation). The same one from one source is saved once.

    Best effort: a failure is logged and never breaks the conversation or report it came from.
    """
    rows = []
    for category, said, better, explanation in items:
        key = sentence_key(said)
        if not key:
            continue
        rows.append(
            {
                "user_id": user_id,
                "category": normalise_category(category),
                "said": said[:300],
                "said_key": key[:300],
                "better": better[:300],
                "explanation": explanation[:300],
                "source": source,
                "source_id": source_id[:64],
            }
        )
    if not rows:
        return
    try:
        async with factory() as db:
            await db.execute(
                insert(GrammarError)
                .values(rows)
                .on_conflict_do_nothing(constraint="uq_grammar_errors_user_id_source_source_id_said_key")
            )
            await db.commit()
    except Exception:
        log.exception("could not save grammar mistakes", extra={"source": source})


class GrammarService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        gateway: AIGateway | None,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.db, self.factory, self.gateway, self.clock = db, session_factory, gateway, clock

    async def _mistakes(self, user_id: uuid.UUID, category: str | None = None) -> list[GrammarError]:
        stmt = select(GrammarError).where(GrammarError.user_id == user_id)
        if category:
            stmt = stmt.where(GrammarError.category == category)
        rows = await self.db.execute(stmt.order_by(GrammarError.created_at.desc()).limit(RECENT_LIMIT))
        return list(rows.scalars().all())

    async def patterns(self, user_id: uuid.UUID) -> dict[str, Any]:
        rows = await self._mistakes(user_id)
        patterns = summarise(
            [Mistake(r.category, r.said, r.better, r.explanation, r.created_at) for r in rows]
        )
        return {
            "total": len(rows),
            "patterns": [
                {
                    "category": p.category,
                    "label": p.label,
                    "count": p.count,
                    "repeated": p.repeated,
                    "last_seen": p.last_seen,
                    "examples": [
                        {"said": e.said, "better": e.better, "explanation": e.explanation} for e in p.examples
                    ],
                }
                for p in patterns
            ],
        }

    async def mistakes(self, user_id: uuid.UUID, category: str | None, limit: int = 50) -> dict[str, Any]:
        if category is not None and category not in CATEGORIES:
            raise AppError("Unknown kind of mistake.", code="unknown_category", status_code=422)
        rows = (await self._mistakes(user_id, category))[:limit]
        return {
            "mistakes": [
                {
                    "category": r.category,
                    "label": CATEGORY_LABELS[r.category],
                    "said": r.said,
                    "better": r.better,
                    "explanation": r.explanation,
                    "source": r.source,
                    "created_at": r.created_at,
                }
                for r in rows
            ]
        }

    # ---- exercises --------------------------------------------------------------------------------
    async def create_exercises(self, user_id: uuid.UUID, category: str) -> dict[str, Any]:
        if category not in CATEGORIES:
            raise AppError("Unknown kind of mistake.", code="unknown_category", status_code=422)
        if self.gateway is None or not self.gateway.configured:
            raise AppError(
                "Exercises are not available yet. The AI model is not set up.",
                code="exercises_unavailable",
                status_code=503,
            )
        recent = (await self._mistakes(user_id, category))[:EXERCISE_EXAMPLES]
        if not recent:
            raise Conflict(
                "You have no mistakes of that kind yet. Have a conversation with the tutor first.",
                code="no_mistakes_yet",
            )
        level = effective_level(
            (
                await self.db.execute(select(UserProfile.current_level).where(UserProfile.user_id == user_id))
            ).scalar_one_or_none()
        )
        examples = [(r.said, r.better) for r in recent]
        await self.db.commit()
        made = await learning_ai.make_exercises(
            self.gateway,
            user_id=user_id,
            category=category,
            level=level,
            examples=examples,
            source_id=f"grammar:{uuid.uuid4().hex}",
        )
        row = GrammarExerciseSet(
            user_id=user_id,
            category=category,
            items=[i.model_dump() for i in made.items],
            created_at=self.clock(),
        )
        self.db.add(row)
        await self.db.commit()
        return self._set_view(row)

    @staticmethod
    def _set_view(row: GrammarExerciseSet) -> dict[str, Any]:
        """The exercise as the learner sees it. The right answers and the explanations stay on the server."""
        return {
            "id": str(row.id),
            "category": row.category,
            "label": CATEGORY_LABELS[row.category],
            "completed": row.completed_at is not None,
            "items": [{"sentence": i["sentence"], "options": i["options"]} for i in row.items],
            "ai_generated": True,
        }

    async def submit(self, user_id: uuid.UUID, set_id: uuid.UUID, answers: list[int]) -> dict[str, Any]:
        row = (
            await self.db.execute(
                select(GrammarExerciseSet)
                .where(GrammarExerciseSet.id == set_id, GrammarExerciseSet.user_id == user_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFound("That exercise was not found.", code="exercise_not_found")
        if row.completed_at is not None:
            raise Conflict("That exercise has already been handed in.", code="already_completed")
        if len(answers) != len(row.items) or any(
            not 0 <= a < len(i["options"]) for a, i in zip(answers, row.items, strict=True)
        ):
            raise AppError(
                "Give one valid answer for each question.", code="invalid_answers", status_code=422
            )
        results = []
        for answer, item in zip(answers, row.items, strict=True):
            results.append(
                {
                    "sentence": item["sentence"],
                    "options": item["options"],
                    "chosen": answer,
                    "correct_index": item["correct_index"],
                    "correct": answer == item["correct_index"],
                    "explanation": item["explanation"],
                }
            )
        score = sum(1 for r in results if r["correct"])
        now = self.clock()
        row.answers, row.score, row.completed_at = answers, score, now
        await self.db.commit()
        await record_activity(self.factory, user_id, "grammar_practice", now)
        return {"id": str(row.id), "score": score, "total": len(results), "results": results}
