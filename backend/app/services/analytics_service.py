"""Progress analytics, computed from the source tables each time. Nothing here is stored.

A learner's data is small (hundreds of rows), so every number is derived on request from the sessions,
evaluations, reviews and mistakes that exist. There is therefore no snapshot that can drift away from
the truth, and nothing to rebuild. If measured load ever says otherwise, snapshots can be added behind
the same functions.

Estimated values (bands) and measured values (minutes, counts, words per minute) are returned in separate
sections and are never added together. Bands are grouped into segments of identical scoring method, and a
trend is only offered inside a segment (see app/core/analytics.py).
"""

import uuid
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.analytics import (
    CRITERIA,
    ScorePoint,
    Totals,
    month_bounds,
    progress_to_target,
    segments,
    sum_by_week,
    totals_delta,
    week_starts,
    window_start,
    within_window,
)
from app.core.analytics import compare as compare_scores
from app.core.errors import AppError, Forbidden, NotFound
from app.core.grammar import CATEGORY_LABELS
from app.core.recommendations import Facts as RecFacts
from app.core.recommendations import recommend
from app.core.scoring_labels import SCORE_LABEL
from app.core.streaks import local_day, streak_stats
from app.models.identity import UserProfile
from app.models.learning import GrammarError, PracticeActivity, UserVocabulary, VocabularyReview
from app.models.practice import IeltsMockTest, PracticeSession, SkillScore, SpeakingEvaluation
from app.models.tutor import TutorSession
from app.services.plan_service import PlanService
from app.services.quota_service import utcnow

LOOKBACK_DAYS = 400
MAX_WEEKS = 26
HISTORY_PAGE = 50


class _Ctx:
    """The learner's time zone, today, target and how far back their plan lets them look."""

    def __init__(self, tz: str | None, today: date, target: float | None, history_days: int | None) -> None:
        self.tz, self.today, self.target = tz, today, target
        self.history_days = history_days
        self.window = window_start(today, history_days)


class AnalyticsService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.db, self.factory, self.clock = db, session_factory, clock

    # ---- loading ----------------------------------------------------------------------------------
    async def _ctx(self, user_id: uuid.UUID) -> _Ctx:
        now = self.clock()
        profile = (
            await self.db.execute(select(UserProfile).where(UserProfile.user_id == user_id))
        ).scalar_one_or_none()
        tz = profile.timezone if profile else None
        resolved = await PlanService(self.db).resolve(user_id, now)
        history = resolved.entitlements.get("history_days")
        target = float(profile.target_band) if profile and profile.target_band is not None else None
        return _Ctx(tz, local_day(now, tz), target, int(history) if history is not None else None)

    def _since(self, ctx: _Ctx) -> datetime:
        return self.clock() - timedelta(days=LOOKBACK_DAYS)

    async def _sessions(self, user_id: uuid.UUID, ctx: _Ctx) -> list[tuple[PracticeSession, date]]:
        rows = (
            (
                await self.db.execute(
                    select(PracticeSession).where(
                        PracticeSession.user_id == user_id,
                        PracticeSession.ended_at.is_not(None),
                        PracticeSession.kind.in_(("ielts_mock", "tutor")),
                        PracticeSession.started_at >= self._since(ctx),
                    )
                )
            )
            .scalars()
            .all()
        )
        out = [(r, local_day(r.started_at, ctx.tz)) for r in rows]
        return [(r, d) for r, d in out if within_window(d, ctx.window)]

    async def _scores(
        self, user_id: uuid.UUID, ctx: _Ctx
    ) -> tuple[list[ScorePoint], dict[str, dict[str, Any]]]:
        evals = (
            (
                await self.db.execute(
                    select(SpeakingEvaluation).where(
                        SpeakingEvaluation.user_id == user_id,
                        SpeakingEvaluation.kind == "ielts_mock",
                        SpeakingEvaluation.status == "ready",
                        SpeakingEvaluation.test_id.is_not(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        ids = [e.id for e in evals]
        bands: dict[uuid.UUID, dict[str, float]] = {i: {} for i in ids}
        if ids:
            for s in (
                await self.db.execute(
                    select(SkillScore).where(
                        SkillScore.evaluation_id.in_(ids), SkillScore.assessment_status == "assessed"
                    )
                )
            ).scalars():
                if s.band is not None:
                    bands[s.evaluation_id][s.criterion] = float(s.band)
        points: list[ScorePoint] = []
        measured: dict[str, dict[str, Any]] = {}
        for e in evals:
            day = local_day(e.created_at, ctx.tz)
            if not within_window(day, ctx.window):
                continue
            tid = str(e.test_id)
            points.append(
                ScorePoint(
                    id=tid,
                    at=e.created_at,
                    day=day,
                    overall=float(e.overall_band) if e.overall_band is not None else None,
                    bands={c: b for c, b in bands[e.id].items() if c in CRITERIA},
                    rubric_version=e.rubric_version,
                    scoring_method=e.scoring_method,
                )
            )
            fluency = (e.signals or {}).get("fluency", {})
            measured[tid] = {
                "words_per_minute": fluency.get("words_per_minute"),
                "fillers_per_100_words": fluency.get("fillers_per_100_words"),
                "word_count": (e.signals or {}).get("word_count"),
            }
        return points, measured

    async def _activity(self, user_id: uuid.UUID, ctx: _Ctx) -> list[tuple[date, str]]:
        rows = (
            await self.db.execute(
                select(PracticeActivity.day, PracticeActivity.kind).where(
                    PracticeActivity.user_id == user_id,
                    PracticeActivity.day >= ctx.today - timedelta(days=LOOKBACK_DAYS),
                )
            )
        ).all()
        return [(d, k) for d, k in rows if within_window(d, ctx.window)]

    async def _dated(self, stmt: Any, ctx: _Ctx) -> list[tuple[date, Any]]:
        rows = (await self.db.execute(stmt)).all()
        out = [(local_day(moment, ctx.tz), extra) for moment, extra in rows]
        return [(d, x) for d, x in out if within_window(d, ctx.window)]

    async def _vocab_added(self, user_id: uuid.UUID, ctx: _Ctx) -> list[tuple[date, Any]]:
        return await self._dated(
            select(UserVocabulary.created_at, UserVocabulary.id).where(UserVocabulary.user_id == user_id), ctx
        )

    async def _reviews(self, user_id: uuid.UUID, ctx: _Ctx) -> list[tuple[date, Any]]:
        return await self._dated(
            select(VocabularyReview.reviewed_at, VocabularyReview.id).where(
                VocabularyReview.user_id == user_id
            ),
            ctx,
        )

    async def _mistakes(self, user_id: uuid.UUID, ctx: _Ctx) -> list[tuple[date, Any]]:
        return await self._dated(
            select(GrammarError.created_at, GrammarError.category).where(GrammarError.user_id == user_id), ctx
        )

    # ---- totals for a span of days ----------------------------------------------------------------
    @staticmethod
    def _totals(
        start: date,
        end: date,
        sessions: list[tuple[PracticeSession, date]],
        activity: list[tuple[date, str]],
        added: list[tuple[date, Any]],
        reviews: list[tuple[date, Any]],
        mistakes: list[tuple[date, Any]],
    ) -> Totals:
        def inside(d: date) -> bool:
            return start <= d <= end

        in_span = [s for s, d in sessions if inside(d)]
        seconds = sum(s.speaking_seconds or 0 for s in in_span)
        return Totals(
            practice_days=len({d for d, _ in activity if inside(d)}),
            speaking_minutes=round(seconds / 60, 1),
            sessions=len(in_span),
            mock_tests=sum(1 for s in in_span if s.kind == "ielts_mock"),
            tutor_conversations=sum(1 for s in in_span if s.kind == "tutor"),
            words_added=sum(1 for d, _ in added if inside(d)),
            word_reviews=sum(1 for d, _ in reviews if inside(d)),
            mistakes=sum(1 for d, _ in mistakes if inside(d)),
        )

    # ---- overview ---------------------------------------------------------------------------------
    async def overview(self, user_id: uuid.UUID) -> dict[str, Any]:
        ctx = await self._ctx(user_id)
        sessions = await self._sessions(user_id, ctx)
        points, _ = await self._scores(user_id, ctx)
        activity = await self._activity(user_id, ctx)
        stats = streak_stats({d for d, _ in activity}, ctx.today)

        segs = segments(points)
        latest_seg = segs[-1] if segs else None
        latest = latest_seg.points[-1] if latest_seg else None
        first = latest_seg.points[0] if latest_seg else None
        progress = progress_to_target(
            first.overall if first else None, latest.overall if latest else None, ctx.target
        )

        vocab = (
            await self.db.execute(
                select(UserVocabulary.status, func.count())
                .where(UserVocabulary.user_id == user_id)
                .group_by(UserVocabulary.status)
            )
        ).all()
        by_status = {str(s): int(n) for s, n in vocab}
        due = (
            await self.db.execute(
                select(func.count())
                .select_from(UserVocabulary)
                .where(UserVocabulary.user_id == user_id, UserVocabulary.due_at <= self.clock())
            )
        ).scalar_one()
        mistakes = await self._mistakes(user_id, ctx)
        kinds = Counter(str(k) for _, k in mistakes)
        weak = next(((k, n) for k, n in kinds.most_common() if k != "other" and n >= 2), None)

        last_day = max((d for d, _ in activity), default=None)
        recs = recommend(
            RecFacts(
                latest_bands=latest.bands if latest else {},
                weak_pattern_label=CATEGORY_LABELS[weak[0]] if weak else None,
                weak_pattern_count=weak[1] if weak else 0,
                due_words=int(due),
                days_since_practice=(ctx.today - last_day).days if last_day else None,
                mock_tests_taken=len(points),
            )
        )
        seconds = sum(s.speaking_seconds or 0 for s, _ in sessions)
        return {
            "history_days": ctx.history_days,
            "timezone": ctx.tz or "UTC",
            "measured": {
                "streak": {
                    "current": stats.current,
                    "longest": stats.longest,
                    "active_today": stats.active_today,
                    "days_this_week": stats.days_this_week,
                },
                "practice_days": len({d for d, _ in activity}),
                "speaking_minutes": round(seconds / 60, 1),
                "sessions": len(sessions),
                "mock_tests": sum(1 for s, _ in sessions if s.kind == "ielts_mock"),
                "tutor_conversations": sum(1 for s, _ in sessions if s.kind == "tutor"),
                "words_in_notebook": sum(by_status.values()),
                "words_learned": by_status.get("learned", 0),
            },
            "estimated": {
                "score_label": SCORE_LABEL,
                "latest_overall": latest.overall if latest else None,
                "latest_date": latest.day if latest else None,
                "criteria": latest.bands if latest else {},
                "rubric_version": latest.rubric_version if latest else None,
                "scoring_method": latest.scoring_method if latest else None,
                "target_band": ctx.target,
                "progress_to_target": progress,
                "mock_tests_scored": len(points),
                "series_count": len(segs),
            },
            "recommendations": [
                {
                    "kind": r.kind,
                    "title": r.title,
                    "reason": r.reason,
                    "path": r.path,
                    "estimated": r.estimated,
                }
                for r in recs
            ],
        }

    # ---- the charts' data ----------------------------------------------------------------------------
    async def progress(self, user_id: uuid.UUID, weeks: int = 12) -> dict[str, Any]:
        weeks = max(1, min(weeks, MAX_WEEKS))
        ctx = await self._ctx(user_id)
        starts = week_starts(ctx.today, weeks)
        if ctx.window is not None:
            starts = [s for s in starts if s + timedelta(days=6) >= ctx.window] or starts[-1:]
        sessions = await self._sessions(user_id, ctx)
        points, measured = await self._scores(user_id, ctx)
        activity = await self._activity(user_id, ctx)
        added = await self._vocab_added(user_id, ctx)
        reviews = await self._reviews(user_id, ctx)
        mistakes = await self._mistakes(user_id, ctx)

        def by_kind(kind: str) -> list[float]:
            return sum_by_week([(d, 1.0) for s, d in sessions if s.kind == kind], starts)

        days_per_week = sum_by_week([(d, 1.0) for d in {d for d, _ in activity}], starts)
        total_before = (
            (
                await self.db.execute(
                    select(UserVocabulary.created_at).where(UserVocabulary.user_id == user_id)
                )
            )
            .scalars()
            .all()
        )
        baseline = sum(1 for moment in total_before if local_day(moment, ctx.tz) < starts[0])
        added_per_week = sum_by_week([(d, 1.0) for d, _ in added], starts)
        cumulative: list[float] = []
        running = float(baseline)
        for n in added_per_week:
            running += n
            cumulative.append(running)

        segs = segments(points)
        return {
            "history_days": ctx.history_days,
            "window_start": ctx.window,
            "weeks": starts,
            "measured": {
                "speaking_minutes": sum_by_week(
                    [(d, (s.speaking_seconds or 0) / 60) for s, d in sessions], starts
                ),
                "practice_days": days_per_week,
                "mock_tests": by_kind("ielts_mock"),
                "tutor_conversations": by_kind("tutor"),
                "words_added": added_per_week,
                "word_reviews": sum_by_week([(d, 1.0) for d, _ in reviews], starts),
                "mistakes": sum_by_week([(d, 1.0) for d, _ in mistakes], starts),
                "words_in_notebook": cumulative,
                "mock_signals": [
                    {"id": p.id, "date": p.day, **measured[p.id]} for p in sorted(points, key=lambda p: p.at)
                ],
            },
            "estimated": {
                "score_label": SCORE_LABEL,
                "target_band": ctx.target,
                "series": [
                    {
                        "rubric_version": s.rubric_version,
                        "scoring_method": s.scoring_method,
                        "points": [
                            {"id": p.id, "date": p.day, "overall": p.overall, "criteria": p.bands}
                            for p in s.points
                        ],
                    }
                    for s in segs
                ],
            },
        }

    # ---- weekly and monthly reports -------------------------------------------------------------------
    async def report(self, user_id: uuid.UUID, kind: str, anchor: date | None) -> dict[str, Any]:
        ctx = await self._ctx(user_id)
        if kind == "weekly":
            base = anchor or ctx.today
            start = base - timedelta(days=base.weekday())
            end = start + timedelta(days=6)
            prev_start, prev_end = start - timedelta(days=7), start - timedelta(days=1)
        else:
            base = anchor or ctx.today
            start, end = month_bounds(base.year, base.month)
            prev_start, prev_end = month_bounds(
                *((base.year - 1, 12) if base.month == 1 else (base.year, base.month - 1))
            )
        sessions = await self._sessions(user_id, ctx)
        points, _ = await self._scores(user_id, ctx)
        activity = await self._activity(user_id, ctx)
        added = await self._vocab_added(user_id, ctx)
        reviews = await self._reviews(user_id, ctx)
        mistakes = await self._mistakes(user_id, ctx)
        cur = self._totals(start, end, sessions, activity, added, reviews, mistakes)
        prev = self._totals(prev_start, prev_end, sessions, activity, added, reviews, mistakes)
        in_period = sorted((p for p in points if start <= p.day <= end), key=lambda p: p.at)
        kinds = Counter(str(k) for d, k in mistakes if start <= d <= end)
        top = kinds.most_common(1)
        partial = ctx.window is not None and start < ctx.window
        return {
            "kind": kind,
            "start": start,
            "end": end,
            "previous_start": prev_start,
            "previous_end": prev_end,
            "partial_by_plan": partial,
            "history_days": ctx.history_days,
            "measured": {
                "current": cur.__dict__,
                "previous": prev.__dict__,
                "change": totals_delta(cur, prev),
                "top_mistake": {
                    "category": top[0][0],
                    "label": CATEGORY_LABELS[top[0][0]],
                    "count": top[0][1],
                }
                if top
                else None,
            },
            "estimated": {
                "score_label": SCORE_LABEL,
                "mock_tests": [
                    {
                        "id": p.id,
                        "date": p.day,
                        "overall": p.overall,
                        "criteria": p.bands,
                        "rubric_version": p.rubric_version,
                        "scoring_method": p.scoring_method,
                    }
                    for p in in_period
                ],
                "methods_in_period": len({p.method_key for p in in_period}),
            },
        }

    # ---- history ------------------------------------------------------------------------------------------
    async def history(
        self, user_id: uuid.UUID, *, kind: str | None, offset: int, limit: int
    ) -> dict[str, Any]:
        ctx = await self._ctx(user_id)
        sessions = sorted(await self._sessions(user_id, ctx), key=lambda x: x[0].started_at, reverse=True)
        if kind:
            sessions = [(s, d) for s, d in sessions if s.kind == kind]
        total = len(sessions)
        page = sessions[offset : offset + min(limit, HISTORY_PAGE)]
        ids = [s.id for s, _ in page]
        tests: dict[uuid.UUID, tuple[uuid.UUID, str]] = {}
        tutors: dict[uuid.UUID, TutorSession] = {}
        if ids:
            for t in (
                await self.db.execute(select(IeltsMockTest).where(IeltsMockTest.session_id.in_(ids)))
            ).scalars():
                tests[t.session_id] = (t.id, t.report_status)
            for ts in (
                await self.db.execute(select(TutorSession).where(TutorSession.session_id.in_(ids)))
            ).scalars():
                tutors[ts.session_id] = ts
        bands: dict[uuid.UUID, tuple[float | None, str]] = {}
        test_ids = [t for t, _ in tests.values()]
        if test_ids:
            for e in (
                await self.db.execute(
                    select(SpeakingEvaluation).where(
                        SpeakingEvaluation.test_id.in_(test_ids), SpeakingEvaluation.status == "ready"
                    )
                )
            ).scalars():
                if e.test_id is not None:
                    bands[e.test_id] = (
                        float(e.overall_band) if e.overall_band is not None else None,
                        e.overall_basis,
                    )
        items: list[dict[str, Any]] = []
        for s, day in page:
            item: dict[str, Any] = {
                "session_id": str(s.id),
                "kind": s.kind,
                "date": day,
                "started_at": s.started_at,
                "status": s.status,
                "duration_seconds": s.duration_seconds,
                "speaking_seconds": s.speaking_seconds,
                "test_id": None,
                "report_status": None,
                "estimated_band": None,
                "band_basis": None,
                "tutor_session_id": None,
                "mode": None,
                "topic": None,
            }
            if s.id in tests:
                test_id, report_status = tests[s.id]
                item.update(test_id=str(test_id), report_status=report_status)
                if test_id in bands:
                    item.update(estimated_band=bands[test_id][0], band_basis=bands[test_id][1])
            if s.id in tutors:
                conversation = tutors[s.id]
                item.update(
                    tutor_session_id=str(conversation.id),
                    mode=conversation.mode,
                    topic=conversation.topic,
                    report_status=conversation.report_status,
                )
            items.append(item)
        return {
            "total": total,
            "offset": offset,
            "items": items,
            "history_days": ctx.history_days,
            "score_label": SCORE_LABEL,
        }

    # ---- comparing two attempts ---------------------------------------------------------------------------
    async def compare(self, user_id: uuid.UUID, first_id: uuid.UUID, second_id: uuid.UUID) -> dict[str, Any]:
        if first_id == second_id:
            raise AppError("Choose two different tests to compare.", code="same_test", status_code=422)
        ctx = await self._ctx(user_id)
        # Look past the plan's window on purpose, so a test outside it can be refused with the real reason.
        full = _Ctx(ctx.tz, ctx.today, ctx.target, None)
        points, measured = await self._scores(user_id, full)
        by_id = {p.id: p for p in points}
        found = [by_id.get(str(first_id)), by_id.get(str(second_id))]
        if any(p is None for p in found):
            raise NotFound("One of those tests has no report to compare.", code="test_not_found")
        older, newer = sorted((p for p in found if p is not None), key=lambda p: p.at)
        if not (within_window(older.day, ctx.window) and within_window(newer.day, ctx.window)):
            raise Forbidden("Your plan does not include history that far back.", code="history_limited")
        result = compare_scores(older, newer)

        def view(p: ScorePoint) -> dict[str, Any]:
            return {
                "id": p.id,
                "date": p.day,
                "overall": p.overall,
                "criteria": p.bands,
                "rubric_version": p.rubric_version,
                "scoring_method": p.scoring_method,
                "measured": measured[p.id],
            }

        signal_change = {
            key: (
                round(float(measured[newer.id][key]) - float(measured[older.id][key]), 1)
                if measured[newer.id].get(key) is not None and measured[older.id].get(key) is not None
                else None
            )
            for key in ("words_per_minute", "fillers_per_100_words", "word_count")
        }
        return {
            "score_label": SCORE_LABEL,
            "older": view(older),
            "newer": view(newer),
            "estimated": {
                "comparable": result.comparable,
                "reason": result.reason,
                "overall_change": result.overall_change,
                "criteria_change": result.changes,
            },
            "measured_change": signal_change,
        }
