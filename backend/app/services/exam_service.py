"""The IELTS mock test: starting it, running its clock, taking answers, and showing the result.

The server owns time. Every read and every write first applies the deadlines that have passed
(`settle_steps`), so a learner who closes the tab, loses the connection or edits their clock still
gets a test that moves on. A background sweep does the same for tests nobody is looking at.

Answers are accepted as audio, stored, and queued. Transcription and scoring happen afterwards in the
evaluation job, so the learner is never kept waiting on a provider between questions.
"""

import hashlib
import logging
import random
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.gateway import AIGateway
from app.core.audio import base_type, check_declared_type
from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.exam import (
    IN_PROGRESS,
    ExamConfig,
    ExamError,
    ExamState,
    Phase,
    Step,
    Turn,
    TurnStatus,
    abandon,
    answer,
    begin_speaking,
    progress,
    seconds_left,
    settle_steps,
    start,
)
from app.core.exam_selection import CardRef, NotEnoughContent, QuestionRef, pick_cue_card, pick_part1
from app.core.quota import Feature
from app.core.scoring_labels import SCORE_LABEL
from app.models.identity import UserPreference
from app.models.practice import (
    CueCard,
    CueCardQuestion,
    IeltsMockTest,
    IeltsQuestion,
    IeltsTestTurn,
    PracticeSession,
    SpeakingEvaluation,
    SpeakingRecording,
    Transcript,
)
from app.services.quota_service import QuotaService, utcnow
from app.speech.interfaces import SpeechToTextProvider
from app.speech.probe import AudioToolsUnavailable, AudioUnreadable
from app.storage.interfaces import ObjectStorage, StorageError, recording_key
from app.tasks.jobs import JobQueue

log = logging.getLogger(__name__)

AudioProbe = Callable[[bytes, str], Awaitable[int]]
MIN_AUDIO_MS = 500
DEFAULT_RETENTION_DAYS = 90
NOTES_MAX_CHARS = 2000
HISTORY_LIMIT = 500


class ExamUnavailable(AppError):
    status_code = 503
    code = "exam_unavailable"


def _exam_error(err: ExamError) -> AppError:
    return AppError(err.message, code=err.code, status_code=409)


class ExamService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        settings: Settings,
        gateway: AIGateway | None,
        stt: SpeechToTextProvider | None,
        storage: ObjectStorage | None,
        jobs: JobQueue,
        probe: AudioProbe,
        clock: Callable[[], datetime] = utcnow,
        rng: random.Random | None = None,
    ) -> None:
        self.db, self.settings = db, settings
        self.gateway, self.stt, self.storage, self.jobs, self.probe = gateway, stt, storage, jobs, probe
        self.clock = clock
        self._phase_before: dict[uuid.UUID, str] = {}
        self.rng = rng or random.Random()  # noqa: S311  (question variety, not security)

    # ---- loading and clock ---------------------------------------------------------------------
    async def _lock(self, test_id: uuid.UUID, user_id: uuid.UUID | None) -> IeltsMockTest:
        stmt = select(IeltsMockTest).where(IeltsMockTest.id == test_id).with_for_update()
        if user_id is not None:
            stmt = stmt.where(IeltsMockTest.user_id == user_id)
        row = (await self.db.execute(stmt)).scalar_one_or_none()
        if row is None:
            # The same answer for "does not exist" and "belongs to someone else".
            raise NotFound("That test was not found.", code="test_not_found")
        self._phase_before[row.id] = row.phase
        return row

    async def _open_turn(self, test_id: uuid.UUID) -> IeltsTestTurn | None:
        stmt = select(IeltsTestTurn).where(IeltsTestTurn.test_id == test_id, IeltsTestTurn.status == "asked")
        return (await self.db.execute(stmt)).scalars().first()

    @staticmethod
    def _config(row: IeltsMockTest) -> ExamConfig:
        return ExamConfig(**row.config)

    @staticmethod
    def _state(row: IeltsMockTest, open_turn: IeltsTestTurn | None) -> ExamState:
        turn = (
            Turn(open_turn.seq, open_turn.part, TurnStatus.ASKED, open_turn.asked_at, open_turn.accept_until)
            if open_turn is not None
            else None
        )
        return ExamState(
            phase=Phase(row.phase),
            phase_started_at=row.phase_started_at,
            phase_deadline_at=row.phase_deadline_at,
            last_activity_at=row.last_activity_at,
            part1_done=row.part1_done,
            part3_done=row.part3_done,
            current_turn=turn,
        )

    def _question_for(self, row: IeltsMockTest, turn: Turn, cfg: ExamConfig) -> tuple[str, uuid.UUID | None]:
        plan = row.plan
        if turn.part == 1:
            item = plan["part1"][turn.seq - 1]
            return str(item["text"]), uuid.UUID(item["id"])
        if turn.part == 2:
            return str(plan["cue_card"]["prompt"]), None
        item = plan["part3"][turn.seq - cfg.part1_questions - 2]
        return str(item["text"]), uuid.UUID(item["id"])

    async def _apply_steps(self, row: IeltsMockTest, steps: list[Step], cfg: ExamConfig) -> ExamState | None:
        """Write what the steps decided: finished turns, new turns and the test's own state."""
        if not steps:
            return None
        seqs = set(
            (
                await self.db.execute(select(IeltsTestTurn.seq).where(IeltsTestTurn.test_id == row.id))
            ).scalars()
        )
        for step in steps:
            if step.finished is not None and step.finished_status is not None:
                await self.db.execute(
                    update(IeltsTestTurn)
                    .where(
                        IeltsTestTurn.test_id == row.id,
                        IeltsTestTurn.seq == step.finished.seq,
                        IeltsTestTurn.status == "asked",
                    )
                    .values(status=step.finished_status.value)
                )
            new = step.state.current_turn
            if new is not None and new.seq not in seqs:
                text, question_id = self._question_for(row, new, cfg)
                self.db.add(
                    IeltsTestTurn(
                        test_id=row.id,
                        user_id=row.user_id,
                        part=new.part,
                        seq=new.seq,
                        question_text=text,
                        question_id=question_id,
                        status="asked",
                        asked_at=new.asked_at,
                        accept_until=new.accept_until,
                    )
                )
                seqs.add(new.seq)
            await self.db.flush()
        final = steps[-1].state
        await self._write_state(row, final)
        return final

    async def _write_state(self, row: IeltsMockTest, state: ExamState) -> None:
        was = row.phase
        row.phase = state.phase.value
        row.phase_started_at = state.phase_started_at
        row.phase_deadline_at = state.phase_deadline_at
        row.last_activity_at = state.last_activity_at
        row.part1_done = state.part1_done
        row.part3_done = state.part3_done
        if was == state.phase.value:
            return
        now = state.phase_started_at or self.clock()
        session = await self.db.get(PracticeSession, row.session_id)
        if state.phase is Phase.PROCESSING:
            row.completed_at = now
            row.report_status = "pending"
            row.report_updated_at = now
            if session is not None:
                spoken_ms = (
                    await self.db.execute(
                        select(func.coalesce(func.sum(SpeakingRecording.duration_ms), 0)).where(
                            SpeakingRecording.session_id == row.session_id
                        )
                    )
                ).scalar_one()
                session.ended_at = now
                session.duration_seconds = max(0, int((now - session.started_at).total_seconds()))
                session.speaking_seconds = int(spoken_ms) // 1000
        elif state.phase is Phase.ABANDONED and session is not None:
            session.status = "abandoned"
            session.ended_at = now
            session.duration_seconds = max(0, int((now - session.started_at).total_seconds()))

    async def _settled(
        self, row: IeltsMockTest, now: datetime
    ) -> tuple[ExamState, ExamConfig, IeltsTestTurn | None]:
        cfg = self._config(row)
        open_turn = await self._open_turn(row.id)
        state = self._state(row, open_turn)
        if state.phase in IN_PROGRESS:
            applied = await self._apply_steps(row, settle_steps(state, now, cfg), cfg)
            if applied is not None:
                state = applied
                open_turn = await self._open_turn(row.id)
        return state, cfg, open_turn

    async def _commit_and_queue(self, row: IeltsMockTest) -> None:
        # Queue the report once, when this call is the one that finished the test.
        queue = (
            row.phase == Phase.PROCESSING.value
            and self._phase_before.get(row.id) != Phase.PROCESSING.value
            and row.report_status == "pending"
        )
        test_id = row.id
        await self.db.commit()
        if queue:
            await self.jobs.enqueue_evaluation(test_id)

    # ---- view ----------------------------------------------------------------------------------
    def _view(
        self,
        row: IeltsMockTest,
        state: ExamState,
        cfg: ExamConfig,
        open_turn: IeltsTestTurn | None,
        now: datetime,
    ) -> dict[str, Any]:
        question: dict[str, Any] | None = None
        if open_turn is not None and state.phase in (Phase.PART1, Phase.PART2_SPEAKING, Phase.PART3):
            allowed = cfg.part2_speak_seconds if open_turn.part == 2 else cfg.answer_seconds(open_turn.part)
            question = {
                "seq": open_turn.seq,
                "part": open_turn.part,
                "text": open_turn.question_text,
                "seconds_allowed": allowed,
            }
        card = None
        if state.phase in (Phase.PART2_PREP, Phase.PART2_SPEAKING):
            card = {
                k: row.plan["cue_card"][k] for k in ("topic", "prompt", "bullet_points", "closing_prompt")
            }
        return {
            "id": str(row.id),
            "phase": state.phase.value,
            "module": row.module,
            "accent": row.accent,
            "server_time": now,
            "phase_deadline_at": state.phase_deadline_at,
            "seconds_left": seconds_left(state, now),
            "progress": progress(state, cfg),
            "question": question,
            "cue_card": card,
            "notes": row.prep_notes if state.phase in (Phase.PART2_PREP, Phase.PART2_SPEAKING) else None,
            "can_start_speaking": state.phase is Phase.PART2_PREP,
            "report_status": row.report_status,
            "started_at": row.started_at,
        }

    # ---- starting -------------------------------------------------------------------------------
    def missing_pieces(self) -> list[str]:
        """What the mock test needs that is not set up. Names only, never settings or secrets."""
        missing = []
        if self.stt is None:
            missing.append("speech_recognition")
        if self.gateway is None or not self.gateway.configured:
            missing.append("ai_model")
        if self.storage is None:
            missing.append("recording_storage")
        return missing

    async def start_test(self, user_id: uuid.UUID, module: str, accent: str | None) -> dict[str, Any]:
        if accent is None:
            preferred = (
                await self.db.execute(select(UserPreference.accent).where(UserPreference.user_id == user_id))
            ).scalar_one_or_none()
            accent = preferred or "en-GB"
        if self.gateway is None or not self.gateway.configured or self.stt is None or self.storage is None:
            raise ExamUnavailable(
                "The mock test is not available yet. It needs speech recognition, an AI model and "
                "recording storage, and one of them is not set up."
            )
        now = self.clock()
        await self._clear_finished_clock(user_id, now)

        cfg = ExamConfig()
        plan = await self._choose_questions(user_id, cfg)
        test_id = uuid.uuid4()
        await QuotaService(self.db, self.clock).reserve(
            user_id, Feature.MOCK_TESTS, 1, source_type="mock_test", source_id=str(test_id)
        )
        try:
            first = start(now, cfg)
            session = PracticeSession(user_id=user_id, kind="ielts_mock", status="active", started_at=now)
            self.db.add(session)
            await self.db.flush()
            row = IeltsMockTest(
                id=test_id,
                user_id=user_id,
                session_id=session.id,
                module=module,
                accent=accent,
                phase=Phase.CREATED.value,
                last_activity_at=now,
                cue_card_id=uuid.UUID(plan["cue_card"]["id"]),
                plan=plan,
                config=asdict(cfg),
                report_status="pending",
                quota_charged=True,
                started_at=now,
            )
            self.db.add(row)
            await self.db.flush()
            await self._apply_steps(row, [Step(first)], cfg)
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            await self._give_back(test_id)
            active = await self._active_test_id(user_id)
            raise Conflict(
                "You already have a mock test in progress.",
                code="test_in_progress",
                details={"test_id": str(active) if active else None},
            ) from None
        except Exception:
            await self.db.rollback()
            await self._give_back(test_id)
            raise
        return await self.get_view(user_id, test_id)

    async def _give_back(self, test_id: uuid.UUID) -> None:
        await QuotaService(self.db, self.clock).refund(
            Feature.MOCK_TESTS, source_type="mock_test", source_id=str(test_id)
        )

    async def _active_test_id(self, user_id: uuid.UUID) -> uuid.UUID | None:
        stmt = select(IeltsMockTest.id).where(
            IeltsMockTest.user_id == user_id,
            IeltsMockTest.phase.in_([p.value for p in IN_PROGRESS]),
        )
        return (await self.db.execute(stmt)).scalars().first()

    async def _clear_finished_clock(self, user_id: uuid.UUID, now: datetime) -> None:
        """A test whose time has run out is moved on first, so it does not block a new one."""
        active = await self._active_test_id(user_id)
        if active is None:
            return
        row = await self._lock(active, user_id)
        await self._settled(row, now)
        still_active = row.phase in {p.value for p in IN_PROGRESS}
        await self._commit_and_queue(row)
        if still_active:
            raise Conflict(
                "You already have a mock test in progress.",
                code="test_in_progress",
                details={"test_id": str(active)},
            )

    async def _choose_questions(self, user_id: uuid.UUID, cfg: ExamConfig) -> dict[str, Any]:
        part1 = (
            await self.db.execute(
                select(IeltsQuestion.id, IeltsQuestion.topic, IeltsQuestion.text).where(
                    IeltsQuestion.part == 1, IeltsQuestion.status == "published"
                )
            )
        ).all()
        usable = (
            (
                await self.db.execute(
                    select(CueCardQuestion.cue_card_id)
                    .join(IeltsQuestion, IeltsQuestion.id == CueCardQuestion.question_id)
                    .where(IeltsQuestion.status == "published")
                    .group_by(CueCardQuestion.cue_card_id)
                    .having(func.count() >= cfg.part3_questions)
                )
            )
            .scalars()
            .all()
        )
        cards = (
            (
                await self.db.execute(
                    select(CueCard).where(CueCard.status == "published", CueCard.id.in_(list(usable)))
                )
            )
            .scalars()
            .all()
        )
        seen_questions = {
            str(q)
            for q in (
                await self.db.execute(
                    select(IeltsTestTurn.question_id)
                    .where(IeltsTestTurn.user_id == user_id, IeltsTestTurn.question_id.is_not(None))
                    .limit(HISTORY_LIMIT * 20)
                )
            ).scalars()
        }
        card_history = [
            str(c)
            for c in (
                await self.db.execute(
                    select(IeltsMockTest.cue_card_id)
                    .where(IeltsMockTest.user_id == user_id, IeltsMockTest.cue_card_id.is_not(None))
                    .order_by(IeltsMockTest.started_at)
                    .limit(HISTORY_LIMIT)
                )
            ).scalars()
        ]
        try:
            picked1 = pick_part1(
                [QuestionRef(str(r.id), r.topic, r.text) for r in part1],
                seen_questions,
                cfg.part1_questions,
                self.rng,
            )
            card_ref = pick_cue_card([CardRef(str(c.id), c.topic) for c in cards], card_history, self.rng)
        except NotEnoughContent as exc:
            log.error("question bank too small for a mock test: %s", exc)
            raise ExamUnavailable("There are not enough practice questions published yet.") from exc
        card = next(c for c in cards if str(c.id) == card_ref.id)
        part3 = (
            await self.db.execute(
                select(IeltsQuestion.id, IeltsQuestion.text)
                .join(CueCardQuestion, CueCardQuestion.question_id == IeltsQuestion.id)
                .where(CueCardQuestion.cue_card_id == card.id, IeltsQuestion.status == "published")
                .order_by(CueCardQuestion.position)
                .limit(cfg.part3_questions)
            )
        ).all()
        return {
            "part1": [{"id": q.id, "text": q.text, "topic": q.topic} for q in picked1],
            "cue_card": {
                "id": str(card.id),
                "topic": card.topic,
                "prompt": card.prompt,
                "bullet_points": list(card.bullet_points),
                "closing_prompt": card.closing_prompt,
            },
            "part3": [{"id": str(q.id), "text": q.text} for q in part3],
        }

    # ---- reading and acting ---------------------------------------------------------------------
    async def get_view(self, user_id: uuid.UUID, test_id: uuid.UUID) -> dict[str, Any]:
        now = self.clock()
        row = await self._lock(test_id, user_id)
        state, cfg, open_turn = await self._settled(row, now)
        view = self._view(row, state, cfg, open_turn, now)
        await self._commit_and_queue(row)
        return view

    async def save_notes(self, user_id: uuid.UUID, test_id: uuid.UUID, notes: str) -> dict[str, Any]:
        if len(notes) > NOTES_MAX_CHARS:
            raise AppError(
                f"Notes can be at most {NOTES_MAX_CHARS} characters.", code="notes_too_long", status_code=422
            )
        now = self.clock()
        row = await self._lock(test_id, user_id)
        state, cfg, open_turn = await self._settled(row, now)
        if state.phase not in (Phase.PART2_PREP, Phase.PART2_SPEAKING):
            await self._commit_and_queue(row)
            raise AppError(
                "Notes can only be written for the Part 2 task.", code="wrong_phase", status_code=409
            )
        row.prep_notes = notes
        view = self._view(row, state, cfg, open_turn, now)
        await self._commit_and_queue(row)
        return view

    async def begin_speaking(self, user_id: uuid.UUID, test_id: uuid.UUID) -> dict[str, Any]:
        now = self.clock()
        row = await self._lock(test_id, user_id)
        state, cfg, open_turn = await self._settled(row, now)
        try:
            new_state = begin_speaking(state, now, cfg)
        except ExamError as err:
            await self._commit_and_queue(row)
            raise _exam_error(err) from None
        await self._apply_steps(row, [Step(new_state)], cfg)
        open_turn = await self._open_turn(row.id)
        view = self._view(row, new_state, cfg, open_turn, now)
        await self._commit_and_queue(row)
        return view

    async def leave(self, user_id: uuid.UUID, test_id: uuid.UUID) -> dict[str, Any]:
        now = self.clock()
        row = await self._lock(test_id, user_id)
        state, cfg, _ = await self._settled(row, now)
        try:
            step = abandon(state, now)
        except ExamError as err:
            await self._commit_and_queue(row)
            raise _exam_error(err) from None
        await self._apply_steps(row, [step], cfg)
        view = self._view(row, step.state, cfg, None, now)
        await self._commit_and_queue(row)
        return view

    async def submit_answer(
        self, user_id: uuid.UUID, test_id: uuid.UUID, seq: int, data: bytes, content_type: str | None
    ) -> dict[str, Any]:
        received = self.clock()
        if self.storage is None:
            raise ExamUnavailable("Recording storage is not available.")
        if not data:
            raise AppError("The recording is empty.", code="audio_empty", status_code=422)
        if len(data) > self.settings.max_audio_bytes:
            raise AppError("The recording is too large.", code="audio_too_large", status_code=413)
        try:
            container = check_declared_type(content_type, data)
        except ValueError as exc:
            raise AppError(str(exc), code="audio_invalid", status_code=415) from None
        try:
            duration_ms = await self.probe(data, container)
        except AudioUnreadable:
            raise AppError(
                "That recording could not be read.", code="audio_unreadable", status_code=422
            ) from None
        except AudioToolsUnavailable:
            log.error("audio tools are unavailable (ffprobe/ffmpeg)")
            raise ExamUnavailable(
                "Recordings cannot be checked right now. Please try again shortly."
            ) from None
        if duration_ms < MIN_AUDIO_MS:
            raise AppError("The recording is too short.", code="audio_too_short", status_code=422)

        row = await self._lock(test_id, user_id)
        state, cfg, open_turn = await self._settled(row, received)
        turn = state.current_turn
        earlier = (
            await self.db.execute(
                select(IeltsTestTurn.status).where(IeltsTestTurn.test_id == test_id, IeltsTestTurn.seq == seq)
            )
        ).scalar_one_or_none()
        if earlier == "skipped":
            await self._commit_and_queue(row)
            raise AppError("Time for that question has run out.", code="too_late", status_code=409)
        if earlier == "answered":
            await self._commit_and_queue(row)
            raise AppError("That question already has an answer.", code="already_answered", status_code=409)
        try:
            after = answer(state, seq, received, cfg)
        except ExamError as err:
            await self._commit_and_queue(row)
            raise _exam_error(err) from None
        assert turn is not None and open_turn is not None
        limit = cfg.part2_speak_seconds if turn.part == 2 else cfg.answer_seconds(turn.part)
        if duration_ms > (limit + cfg.grace_seconds) * 1000:
            await self._commit_and_queue(row)
            raise AppError(
                "The recording is longer than the time allowed.", code="audio_too_long", status_code=422
            )

        recording_id = uuid.uuid4()
        key = recording_key(user_id, recording_id, container)
        mime = base_type(content_type)
        try:
            await self.storage.put(key, data, mime)
        except StorageError:
            log.exception("could not store a recording")
            await self._commit_and_queue(row)
            raise ExamUnavailable("Your recording could not be saved. Please try again.") from None
        try:
            days = await self._retention_days(user_id)
            self.db.add(
                SpeakingRecording(
                    id=recording_id,
                    user_id=user_id,
                    session_id=row.session_id,
                    storage_key=key,
                    mime_type=mime,
                    size_bytes=len(data),
                    duration_ms=duration_ms,
                    sha256=hashlib.sha256(data).hexdigest(),
                    source="mock_test",
                    # 0 days means "do not keep it". The audio is needed once, for transcription, so it is
                    # given a short life here and removed as soon as the report is made.
                    retention_expires_at=received + timedelta(days=days if days > 0 else 1),
                )
            )
            await self.db.flush()
            await self.db.execute(
                update(IeltsTestTurn)
                .where(IeltsTestTurn.id == open_turn.id)
                .values(recording_id=recording_id, answered_at=received)
            )
            await self._apply_steps(row, [Step(after, turn, TurnStatus.ANSWERED)], cfg)
            view = self._view(row, after, cfg, await self._open_turn(row.id), received)
            await self._commit_and_queue(row)
        except Exception:
            await self.db.rollback()
            try:
                await self.storage.delete(key)
            except StorageError:
                log.exception("could not remove an orphaned recording", extra={"key": key})
            raise
        return view

    async def _retention_days(self, user_id: uuid.UUID) -> int:
        days = (
            await self.db.execute(
                select(UserPreference.recording_retention_days).where(UserPreference.user_id == user_id)
            )
        ).scalar_one_or_none()
        return DEFAULT_RETENTION_DAYS if days is None else int(days)

    # ---- history and results --------------------------------------------------------------------
    async def list_tests(self, user_id: uuid.UUID, limit: int = 20) -> list[dict[str, Any]]:
        stmt = (
            select(IeltsMockTest, SpeakingEvaluation.overall_band, SpeakingEvaluation.overall_basis)
            .outerjoin(SpeakingEvaluation, SpeakingEvaluation.test_id == IeltsMockTest.id)
            .where(IeltsMockTest.user_id == user_id)
            .order_by(IeltsMockTest.started_at.desc())
            .limit(limit)
        )
        out: list[dict[str, Any]] = []
        for test, band, basis in (await self.db.execute(stmt)).all():
            out.append(
                {
                    "id": str(test.id),
                    "started_at": test.started_at,
                    "phase": test.phase,
                    "report_status": test.report_status,
                    "overall_band": float(band) if band is not None else None,
                    "overall_basis": basis,
                    "score_label": SCORE_LABEL if band is not None else None,
                }
            )
        return out

    async def get_report(self, user_id: uuid.UUID, test_id: uuid.UUID) -> dict[str, Any]:
        # Reading applies any deadlines that have passed, and raises the same error for a missing test
        # and for someone else's.
        await self.get_view(user_id, test_id)
        row = (
            await self.db.execute(
                select(IeltsMockTest).where(IeltsMockTest.id == test_id, IeltsMockTest.user_id == user_id)
            )
        ).scalar_one()
        body: dict[str, Any] = {
            "test_id": str(row.id),
            "phase": row.phase,
            "status": row.report_status
            if row.phase in ("processing", "completed", "failed")
            else "not_ready",
            "started_at": row.started_at,
            "error": None,
            "evaluation": None,
            "turns": [],
        }
        if row.phase == "abandoned":
            body["status"] = "abandoned"
            return body
        if row.report_status == "failed":
            body["error"] = {"code": row.report_error, "message": failure_message(row.report_error)}
        evaluation = (
            await self.db.execute(select(SpeakingEvaluation).where(SpeakingEvaluation.test_id == row.id))
        ).scalar_one_or_none()
        if evaluation is not None and evaluation.status == "ready":
            body["evaluation"] = {
                "id": str(evaluation.id),
                "created_at": evaluation.created_at,
                "provider": evaluation.provider,
                "model": evaluation.model,
                "prompt_version": evaluation.prompt_version,
                "rubric_version": evaluation.rubric_version,
                "scoring_method": evaluation.scoring_method,
                "is_estimate": evaluation.is_estimate,
                "report": evaluation.report,
                "signals": evaluation.signals,
            }
        body["turns"] = await self._turn_summaries(row.id)
        return body

    async def _turn_summaries(self, test_id: uuid.UUID) -> list[dict[str, Any]]:
        stmt = (
            select(
                IeltsTestTurn, Transcript.text, SpeakingRecording.deleted_at, SpeakingRecording.duration_ms
            )
            .outerjoin(Transcript, Transcript.id == IeltsTestTurn.transcript_id)
            .outerjoin(SpeakingRecording, SpeakingRecording.id == IeltsTestTurn.recording_id)
            .where(IeltsTestTurn.test_id == test_id)
            .order_by(IeltsTestTurn.seq)
        )
        return [
            {
                "seq": t.seq,
                "part": t.part,
                "question": t.question_text,
                "status": t.status,
                "transcript": text,
                "has_audio": t.recording_id is not None and deleted_at is None,
                "duration_ms": duration,
            }
            for t, text, deleted_at, duration in (await self.db.execute(stmt)).all()
        ]

    # ---- recordings -----------------------------------------------------------------------------
    async def _recording_for_turn(
        self, user_id: uuid.UUID, test_id: uuid.UUID, seq: int
    ) -> SpeakingRecording:
        stmt = (
            select(SpeakingRecording)
            .join(IeltsTestTurn, IeltsTestTurn.recording_id == SpeakingRecording.id)
            .where(
                IeltsTestTurn.test_id == test_id,
                IeltsTestTurn.seq == seq,
                IeltsTestTurn.user_id == user_id,
                SpeakingRecording.user_id == user_id,
            )
        )
        recording = (await self.db.execute(stmt)).scalar_one_or_none()
        if recording is None:
            raise NotFound("That recording was not found.", code="recording_not_found")
        if recording.deleted_at is not None or recording.storage_key is None:
            raise NotFound("That recording has been deleted.", code="recording_deleted")
        return recording

    async def read_audio(self, user_id: uuid.UUID, test_id: uuid.UUID, seq: int) -> tuple[bytes, str]:
        if self.storage is None:
            raise ExamUnavailable("Recording storage is not available.")
        recording = await self._recording_for_turn(user_id, test_id, seq)
        assert recording.storage_key is not None
        try:
            return await self.storage.get(recording.storage_key), recording.mime_type
        except StorageError:
            log.exception("could not read a recording")
            raise ExamUnavailable("The recording could not be loaded. Please try again.") from None

    async def delete_audio(self, user_id: uuid.UUID, test_id: uuid.UUID, seq: int) -> None:
        """Remove the audio and keep a tombstone, so the report and transcript stay."""
        if self.storage is None:
            raise ExamUnavailable("Recording storage is not available.")
        recording = await self._recording_for_turn(user_id, test_id, seq)
        assert recording.storage_key is not None
        try:
            await self.storage.delete(recording.storage_key)
        except StorageError:
            log.exception("could not delete a recording")
            raise ExamUnavailable("The recording could not be deleted. Please try again.") from None
        recording.storage_key = None
        recording.deleted_at = self.clock()
        await self.db.commit()

    # ---- background sweep -----------------------------------------------------------------------
    async def sweep(self, limit: int = 200) -> dict[str, int]:
        """Apply deadlines to tests nobody is looking at, and requeue reports that were never produced."""
        now = self.clock()
        grace = timedelta(seconds=30)
        idle = timedelta(minutes=ExamConfig().idle_abandon_minutes)
        in_progress = [p.value for p in IN_PROGRESS]
        due = (
            await self.db.execute(
                select(IeltsMockTest.id, IeltsMockTest.user_id)
                .where(
                    IeltsMockTest.phase.in_(in_progress),
                    (IeltsMockTest.phase_deadline_at < now - grace)
                    | (IeltsMockTest.last_activity_at < now - idle),
                )
                .limit(limit)
            )
        ).all()
        for test_id, user_id in due:
            row = await self._lock(test_id, user_id)
            await self._settled(row, now)
            await self._commit_and_queue(row)

        stale = now - timedelta(minutes=15)
        await self.db.execute(
            update(IeltsMockTest)
            .where(
                IeltsMockTest.phase == "processing",
                IeltsMockTest.report_status == "processing",
                IeltsMockTest.report_updated_at < stale,
            )
            .values(report_status="pending", report_updated_at=now)
        )
        await self.db.commit()
        waiting = (
            (
                await self.db.execute(
                    select(IeltsMockTest.id)
                    .where(
                        IeltsMockTest.phase == "processing",
                        IeltsMockTest.report_status == "pending",
                        IeltsMockTest.report_updated_at < now - timedelta(minutes=2),
                    )
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        for test_id in waiting:
            await self.jobs.enqueue_evaluation(test_id)
        return {"settled": len(due), "requeued": len(waiting)}


FAILURE_MESSAGES = {
    "too_few_answers": (
        "You answered too few questions for a score to mean anything. "
        "Try again and answer as many questions as you can."
    ),
    "too_little_speech": "There was too little speech to give a score. Check your microphone and try again.",
    "evidence_unverifiable": (
        "A score could not be backed by what you said, so none was produced. "
        "Your test allowance was given back."
    ),
    "cost_ceiling_reached": (
        "Your AI usage limit for this month was reached. Your test allowance was given back."
    ),
}
DEFAULT_FAILURE = "The report could not be produced. Your test allowance was given back."


def failure_message(code: str | None) -> str:
    return FAILURE_MESSAGES.get(code or "", DEFAULT_FAILURE)
