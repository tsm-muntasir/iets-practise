"""Turning a finished mock test into a report: transcribe, measure, evaluate, verify, save.

Runs in a background job. It can be called again for the same test without harm: a test is claimed with
one conditional UPDATE, transcripts already saved are not made again, and a report is saved once.

Failure rules (docs/QUOTAS.md):
  - a provider or our own fault gives the mock test allowance back, because the learner got nothing;
  - too little speech does not, because the learner used the test and there was nothing to score.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.evaluation import (
    PROMPT_VERSION,
    EvaluationRejected,
    TurnText,
    build_report_json,
    evaluate,
)
from app.ai.gateway import AIGateway
from app.core.errors import AppError
from app.core.evaluation_rules import (
    RUBRIC_VERSION,
    SCORING_METHOD,
    assemble_overall,
    combine_timed_words,
    insufficient_speech,
    reliability_warnings,
)
from app.core.provider_errors import (
    ProviderAuthError,
    ProviderBadRequest,
    ProviderError,
    ProviderNotConfigured,
    ProviderQuotaExhausted,
    ProviderUnavailable,
)
from app.core.quota import Feature
from app.core.speech_signals import TimedWord, fluency_signals, lexical_signals, syntax_signals, tokenize
from app.models.identity import UserPreference
from app.models.practice import (
    IeltsMockTest,
    IeltsTestTurn,
    PracticeSession,
    SkillScore,
    SpeakingEvaluation,
    SpeakingRecording,
)
from app.models.practice import Transcript as TranscriptRow
from app.services.activity import record_activity
from app.services.exam_service import DEFAULT_RETENTION_DAYS
from app.services.grammar_service import ingest_mistakes
from app.services.quota_service import QuotaService, utcnow
from app.services.speech_usage import log_speech_usage
from app.speech.interfaces import AudioInput, Locale, SpeechToTextProvider
from app.storage.interfaces import ObjectStorage, StorageError

log = logging.getLogger(__name__)

_NOT_WORTH_RETRYING = (ProviderAuthError, ProviderNotConfigured, ProviderQuotaExhausted, ProviderBadRequest)


class RetryEvaluation(Exception):
    """The job should run again later. The test has been put back in the waiting state."""


class _Failure(Exception):
    """Why the report could not be made. `refund` gives the allowance back, `retry` asks for another run."""

    def __init__(self, code: str, *, refund: bool, retry: bool = False) -> None:
        super().__init__(code)
        self.code, self.refund, self.retry = code, refund, retry


def _number(value: float | int | None) -> float | None:
    return None if value is None else float(value)


class EvaluationService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        gateway: AIGateway,
        stt: SpeechToTextProvider,
        storage: ObjectStorage,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self._factory, self.gateway, self.stt, self.storage, self.clock = (
            session_factory,
            gateway,
            stt,
            storage,
            clock,
        )

    async def run(self, test_id: uuid.UUID, *, last_attempt: bool) -> str:
        """Returns "ready", "failed" or "skipped". Raises RetryEvaluation when the job should run again."""
        if not await self._claim(test_id):
            return "skipped"
        try:
            await self._produce(test_id)
        except _Failure as failure:
            return await self._handle(test_id, failure, last_attempt)
        except Exception as exc:
            return await self._handle(test_id, self._classify(exc), last_attempt)
        return "ready"

    # ---- failure handling ----------------------------------------------------------------------
    @staticmethod
    def _classify(exc: Exception) -> _Failure:
        if isinstance(exc, EvaluationRejected):
            return _Failure(exc.code, refund=True)
        if isinstance(exc, ProviderError):
            log.warning("evaluation provider error", extra={"error_code": exc.code, "provider": exc.provider})
            return _Failure(exc.code, refund=True, retry=not isinstance(exc, _NOT_WORTH_RETRYING))
        if isinstance(exc, AppError):  # for example the monthly cost ceiling
            return _Failure(exc.code, refund=True)
        log.exception("evaluation failed unexpectedly")
        return _Failure("internal_error", refund=True, retry=True)

    async def _handle(self, test_id: uuid.UUID, failure: _Failure, last_attempt: bool) -> str:
        if failure.retry and not last_attempt:
            async with self._factory() as db:
                await db.execute(
                    update(IeltsMockTest)
                    .where(IeltsMockTest.id == test_id)
                    .values(report_status="pending", report_updated_at=self.clock())
                )
                await db.commit()
            raise RetryEvaluation(failure.code)
        await self._mark_failed(test_id, failure)
        return "failed"

    async def _mark_failed(self, test_id: uuid.UUID, failure: _Failure) -> None:
        now = self.clock()
        async with self._factory() as db:
            test = await db.get(IeltsMockTest, test_id)
            if test is None:
                return
            test.report_status = "failed"
            test.report_error = failure.code[:60]
            test.report_updated_at = now
            test.phase = "failed"
            session = await db.get(PracticeSession, test.session_id)
            if session is not None:
                session.status = "failed"
            user_id = test.user_id
            await db.commit()
        if failure.refund:
            async with self._factory() as db:
                await QuotaService(db, self.clock).refund(
                    Feature.MOCK_TESTS, source_type="mock_test", source_id=str(test_id)
                )
        await self._drop_audio_if_not_kept(test_id, user_id)

    # ---- the work ------------------------------------------------------------------------------
    async def _claim(self, test_id: uuid.UUID) -> bool:
        async with self._factory() as db:
            claimed = (
                await db.execute(
                    update(IeltsMockTest)
                    .where(
                        IeltsMockTest.id == test_id,
                        IeltsMockTest.phase == "processing",
                        IeltsMockTest.report_status == "pending",
                    )
                    .values(
                        report_status="processing",
                        report_updated_at=self.clock(),
                        report_attempts=IeltsMockTest.report_attempts + 1,
                    )
                    .returning(IeltsMockTest.id)
                )
            ).scalar_one_or_none()
            await db.commit()
        return claimed is not None

    async def _transcribe_missing(self, test_id: uuid.UUID) -> None:
        async with self._factory() as db:
            test = await db.get(IeltsMockTest, test_id)
            assert test is not None
            accent: Locale = "en-GB" if test.accent == "en-GB" else "en-US"
            turns = (
                (
                    await db.execute(
                        select(IeltsTestTurn).where(
                            IeltsTestTurn.test_id == test_id,
                            IeltsTestTurn.status == "answered",
                            IeltsTestTurn.transcript_id.is_(None),
                            IeltsTestTurn.recording_id.is_not(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            for turn in turns:
                recording = await db.get(SpeakingRecording, turn.recording_id)
                if recording is None or recording.storage_key is None:
                    continue  # the learner deleted this audio before it was transcribed
                try:
                    data = await self.storage.get(recording.storage_key)
                except StorageError as exc:
                    raise ProviderUnavailable("recording storage is unavailable", provider="storage") from exc
                seconds = max(0, round(recording.duration_ms / 1000)) if recording.duration_ms else None
                try:
                    result = await self.stt.transcribe(
                        AudioInput(
                            data=data, mime_type=recording.mime_type, duration_ms=recording.duration_ms
                        ),
                        language_hint=accent,
                    )
                except ProviderError as exc:
                    await log_speech_usage(
                        self._factory,
                        capability="stt",
                        feature="ielts_transcribe",
                        provider=exc.provider or self.stt.name,
                        model=None,
                        user_id=turn.user_id,
                        audio_seconds=seconds,
                        error_code=exc.code,
                    )
                    raise
                await log_speech_usage(
                    self._factory,
                    capability="stt",
                    feature="ielts_transcribe",
                    provider=result.provider,
                    model=result.model,
                    user_id=turn.user_id,
                    audio_seconds=seconds,
                )
                row = TranscriptRow(
                    user_id=turn.user_id,
                    recording_id=recording.id,
                    session_id=test.session_id,
                    text=result.text,
                    words=[
                        {
                            "word": w.word,
                            "start_ms": w.start_ms,
                            "end_ms": w.end_ms,
                            "confidence": w.confidence,
                        }
                        for w in result.words
                    ],
                    language=result.language,
                    provider=result.provider,
                    model=result.model,
                    mean_confidence=Decimal(str(round(result.mean_confidence, 3)))
                    if result.mean_confidence is not None
                    else None,
                )
                db.add(row)
                await db.flush()
                turn.transcript_id = row.id
                await db.commit()  # keep the work done so far if a later answer fails

    async def _produce(self, test_id: uuid.UUID) -> None:
        await self._transcribe_missing(test_id)
        async with self._factory() as db:
            test = await db.get(IeltsMockTest, test_id)
            assert test is not None
            rows = (
                await db.execute(
                    select(IeltsTestTurn, TranscriptRow)
                    .outerjoin(TranscriptRow, TranscriptRow.id == IeltsTestTurn.transcript_id)
                    .where(IeltsTestTurn.test_id == test_id)
                    .order_by(IeltsTestTurn.seq)
                )
            ).all()
            user_id, session_id = test.user_id, test.session_id

        texts: list[TurnText] = []
        word_lists: list[list[TimedWord]] = []
        confidences: list[float] = []
        for turn, transcript in rows:
            if transcript is None or not transcript.text.strip():
                continue
            texts.append(TurnText(turn.seq, turn.part, turn.question_text, transcript.text.strip()))
            word_lists.append(
                [
                    TimedWord(str(w["word"]), int(w["start_ms"]), int(w["end_ms"]), w.get("confidence"))
                    for w in transcript.words
                ]
            )
            if transcript.mean_confidence is not None:
                confidences.append(float(transcript.mean_confidence))

        learner = "\n".join(t.answer for t in texts)
        total_words = len(tokenize(learner))
        reason = insufficient_speech(total_words, len(texts))
        if reason is not None:
            raise _Failure(reason, refund=False)

        timed = combine_timed_words(word_lists)
        fluency = fluency_signals(timed)
        signals: dict[str, Any] = {
            "word_count": total_words,
            "answered_questions": len(texts),
            "total_questions": len(rows),
            "fluency": fluency,
            "lexical": lexical_signals(learner),
            "syntax": syntax_signals(learner),
        }
        evaluated = await evaluate(
            self.gateway, user_id=user_id, test_id=str(test_id), turns=texts, signals=signals
        )

        r = evaluated.report
        bands: dict[str, float | None] = {
            "fluency_coherence": r.fluency_coherence.band,
            "lexical_resource": r.lexical_resource.band,
            "grammar_range_accuracy": r.grammar_range_accuracy.band,
            "pronunciation": None,
        }
        overall = assemble_overall(bands)
        word_confidence = _number(fluency.get("mean_confidence"))
        whole_confidence = sum(confidences) / len(confidences) if confidences else None
        warnings = reliability_warnings(
            mean_confidence=word_confidence if word_confidence is not None else whole_confidence,
            low_confidence_fraction=_number(fluency.get("low_confidence_fraction")),
            has_word_timings=bool(timed),
            answered_turns=len(texts),
            total_turns=len(rows),
            total_words=total_words,
        )
        report = build_report_json(evaluated, overall=overall, warnings=warnings)

        async with self._factory() as db:
            evaluation = SpeakingEvaluation(
                user_id=user_id,
                session_id=session_id,
                test_id=test_id,
                kind="ielts_mock",
                status="ready",
                rubric_version=RUBRIC_VERSION,
                scoring_method=SCORING_METHOD,
                prompt_version=PROMPT_VERSION,
                provider=evaluated.provider,
                model=evaluated.model,
                overall_band=Decimal(str(overall[0])) if overall[0] is not None else None,
                overall_basis=overall[1],
                is_estimate=True,
                report=report,
                signals=signals,
            )
            db.add(evaluation)
            await db.flush()
            for criterion, band in bands.items():
                db.add(
                    SkillScore(
                        evaluation_id=evaluation.id,
                        user_id=user_id,
                        criterion=criterion,
                        assessment_status="assessed" if band is not None else "not_assessed",
                        band=Decimal(str(band)) if band is not None else None,
                        method="llm_rubric_v1" if band is not None else "none",
                        rubric_version=RUBRIC_VERSION,
                        scoring_method=SCORING_METHOD,
                    )
                )
            test = await db.get(IeltsMockTest, test_id)
            assert test is not None
            test.report_status = "ready"
            test.report_error = None
            test.report_updated_at = self.clock()
            test.phase = "completed"
            session = await db.get(PracticeSession, session_id)
            if session is not None:
                session.status = "completed"
            await db.commit()
        await record_activity(self._factory, user_id, "mock_test", self.clock())
        await ingest_mistakes(
            self._factory,
            user_id,
            source="mock_test",
            source_id=str(test_id),
            items=[(i.category, i.said, i.better, i.explanation) for i in r.grammar_issues],
        )
        await self._drop_audio_if_not_kept(test_id, user_id)

    # ---- audio the learner chose not to keep ------------------------------------------------------
    async def _drop_audio_if_not_kept(self, test_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """A retention of 0 days means the audio is only kept long enough to be transcribed."""
        try:
            async with self._factory() as db:
                days = (
                    await db.execute(
                        select(UserPreference.recording_retention_days).where(
                            UserPreference.user_id == user_id
                        )
                    )
                ).scalar_one_or_none()
                if (DEFAULT_RETENTION_DAYS if days is None else int(days)) != 0:
                    return
                recordings = (
                    (
                        await db.execute(
                            select(SpeakingRecording)
                            .join(IeltsTestTurn, IeltsTestTurn.recording_id == SpeakingRecording.id)
                            .where(IeltsTestTurn.test_id == test_id, SpeakingRecording.deleted_at.is_(None))
                        )
                    )
                    .scalars()
                    .all()
                )
                for recording in recordings:
                    if recording.storage_key is not None:
                        await self.storage.delete(recording.storage_key)
                    recording.storage_key = None
                    recording.deleted_at = self.clock()
                await db.commit()
        except Exception:
            # The retention sweep removes it later, so this is not worth failing the report for.
            log.exception("could not drop audio after evaluation", extra={"test_id": str(test_id)})
