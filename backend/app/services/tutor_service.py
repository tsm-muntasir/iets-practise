"""The AI speaking tutor: starting a conversation, taking turns, ending it, and the final feedback.

Turn-based. A spoken turn is: check the audio, take the speaking seconds from the daily allowance, transcribe,
ask the tutor for a reply, save both messages. A typed turn skips the audio and takes one text request.
Anything that fails after the allowance was taken gives it back.

The audio of a tutor turn is transcribed and then discarded. Only the text is kept, so there is no recording
to store, play back or delete. (Mock test answers are different: those are kept for the learner to replay.)
"""

import logging
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai import tutor as tutor_ai
from app.ai.gateway import AIGateway
from app.core.audio import base_type, check_declared_type
from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound, TooManyRequests
from app.core.provider_errors import (
    ProviderAuthError,
    ProviderBadRequest,
    ProviderError,
    ProviderNotConfigured,
    ProviderQuotaExhausted,
)
from app.core.quota import Feature
from app.core.rate_limit import RateLimiter
from app.core.tutor import (
    IDLE_MINUTES,
    MAX_TEXT_CHARS,
    MAX_TOPIC_CHARS,
    MAX_TURN_AUDIO_SECONDS,
    MAX_USER_TURNS,
    MIN_AUDIO_MS,
    Msg,
    effective_level,
    plan_summary,
    recent_history,
    render_history,
    should_report,
    speaking_seconds_for,
)
from app.models.identity import UserPreference, UserProfile
from app.models.practice import PracticeSession
from app.models.practice import Transcript as TranscriptRow
from app.models.tutor import ConversationMessage, TutorSession
from app.services.activity import record_activity
from app.services.exam_service import AudioProbe
from app.services.grammar_service import ingest_mistakes
from app.services.plan_service import PlanService
from app.services.quota_service import QuotaService, utcnow
from app.services.speech_usage import log_speech_usage
from app.speech.interfaces import AudioInput, Locale, SpeechToTextProvider, TextToSpeechProvider
from app.speech.interfaces import Transcript as SpeechTranscript
from app.speech.probe import AudioToolsUnavailable, AudioUnreadable
from app.tasks.jobs import JobQueue

log = logging.getLogger(__name__)
NO_LONGER_ACTIVE = ("ended", "abandoned")
_NOT_WORTH_RETRYING = (ProviderAuthError, ProviderNotConfigured, ProviderQuotaExhausted, ProviderBadRequest)
DISCLAIMER = "AI-generated feedback. It can contain mistakes, so check anything that surprises you."


class TutorUnavailable(AppError):
    status_code = 503
    code = "tutor_unavailable"


def _locale(value: str) -> Locale:
    return "en-GB" if value == "en-GB" else "en-US"


class TutorService:
    def __init__(
        self,
        db: AsyncSession,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        gateway: AIGateway | None,
        stt: SpeechToTextProvider | None,
        tts: TextToSpeechProvider | None,
        jobs: JobQueue,
        limiter: RateLimiter,
        probe: AudioProbe,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.db, self.factory, self.settings = db, session_factory, settings
        self.gateway, self.stt, self.tts, self.jobs = gateway, stt, tts, jobs
        self.limiter, self.probe, self.clock = limiter, probe, clock

    # ---- what is set up -------------------------------------------------------------------------
    def capabilities(self) -> dict[str, Any]:
        text = self.gateway is not None and self.gateway.configured
        return {
            "available": text,
            "voice_input": text and self.stt is not None,
            "voice_output": text and self.tts is not None,
            "missing": [] if text else ["ai_model"],
        }

    def _require_text(self) -> AIGateway:
        if self.gateway is None or not self.gateway.configured:
            raise TutorUnavailable(
                "The tutor is not available yet. It needs the AI model, and that is not set up."
            )
        return self.gateway

    # ---- loading --------------------------------------------------------------------------------
    async def _owned(self, user_id: uuid.UUID, session_id: uuid.UUID) -> TutorSession:
        row = (
            await self.db.execute(
                select(TutorSession).where(TutorSession.id == session_id, TutorSession.user_id == user_id)
            )
        ).scalar_one_or_none()
        if row is None:
            # The same answer for "does not exist" and "belongs to someone else".
            raise NotFound("That conversation was not found.", code="tutor_session_not_found")
        return row

    async def _messages(self, session_id: uuid.UUID) -> list[ConversationMessage]:
        stmt = (
            select(ConversationMessage)
            .where(ConversationMessage.tutor_session_id == session_id)
            .order_by(ConversationMessage.seq)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    @staticmethod
    def _message_view(m: ConversationMessage) -> dict[str, Any]:
        return {
            "seq": m.seq,
            "role": m.role,
            "content": m.content,
            "input_mode": m.input_mode,
            "corrections": m.corrections,
            "created_at": m.created_at,
        }

    def _session_view(
        self, ts: TutorSession, messages: list[ConversationMessage] | None = None
    ) -> dict[str, Any]:
        return {
            "id": str(ts.id),
            "mode": ts.mode,
            "topic": ts.topic,
            "level": ts.level,
            "feedback_mode": ts.feedback_mode,
            "accent": ts.accent,
            "status": ts.status,
            "user_turns": ts.user_turns,
            "turns_left": max(0, MAX_USER_TURNS - ts.user_turns),
            "report_status": ts.report_status,
            "started_at": ts.started_at,
            "ended_at": ts.ended_at,
            "messages": [self._message_view(m) for m in messages] if messages is not None else [],
        }

    # ---- starting -------------------------------------------------------------------------------
    async def start_session(
        self,
        user_id: uuid.UUID,
        *,
        mode: str,
        topic: str | None,
        feedback_mode: str | None,
        level: str | None,
        accent: str | None,
    ) -> dict[str, Any]:
        gateway = self._require_text()
        prefs = (
            await self.db.execute(select(UserPreference).where(UserPreference.user_id == user_id))
        ).scalar_one_or_none()
        profile = (
            await self.db.execute(select(UserProfile).where(UserProfile.user_id == user_id))
        ).scalar_one_or_none()
        chosen_level = effective_level(level or (profile.current_level if profile else None))
        chosen_accent = accent or (prefs.accent if prefs else "en-GB")
        chosen_feedback = feedback_mode or (prefs.feedback_mode if prefs else "natural")
        clean_topic = (topic or "").strip()[:MAX_TOPIC_CHARS] or None

        now = self.clock()
        await self._end_idle(user_id, now)
        await self._check_concurrency(user_id, now)

        session_id = uuid.uuid4()
        source = f"tutor-open:{session_id}"
        text, provider, model = await tutor_ai.opening(
            gateway, user_id=user_id, mode=mode, level=chosen_level, topic=clean_topic, source_id=source
        )
        try:
            # One start at a time per learner, so two quick requests cannot both pass the limit.
            await self.db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(user_id), 0))))
            await self._check_concurrency(user_id, now)
            practice = PracticeSession(user_id=user_id, kind="tutor", status="active", started_at=now)
            self.db.add(practice)
            await self.db.flush()
            ts = TutorSession(
                id=session_id,
                user_id=user_id,
                session_id=practice.id,
                mode=mode,
                topic=clean_topic,
                level=chosen_level,
                feedback_mode=chosen_feedback,
                accent=chosen_accent,
                status="active",
                last_activity_at=now,
                started_at=now,
            )
            self.db.add(ts)
            await self.db.flush()
            self.db.add(
                ConversationMessage(
                    tutor_session_id=ts.id,
                    user_id=user_id,
                    seq=1,
                    role="assistant",
                    content=text,
                    provider=provider,
                    model=model,
                )
            )
            await self.db.commit()
        except Conflict:
            await self.db.rollback()
            await QuotaService(self.db, self.clock).refund(
                Feature.AI_TEXT_REQUESTS, source_type="ai_call", source_id=source
            )
            raise
        return await self.get_session(user_id, session_id)

    async def _check_concurrency(self, user_id: uuid.UUID, now: datetime) -> None:
        resolved = await PlanService(self.db).resolve(user_id, now)
        limit = int(resolved.entitlements["max_concurrent_sessions"])
        active = (
            (
                await self.db.execute(
                    select(TutorSession.id).where(
                        TutorSession.user_id == user_id, TutorSession.status == "active"
                    )
                )
            )
            .scalars()
            .all()
        )
        if len(active) >= limit:
            raise Conflict(
                "You already have a conversation open. End it before starting another.",
                code="too_many_sessions",
                details={"session_ids": [str(a) for a in active], "limit": limit},
            )

    async def _end_idle(self, user_id: uuid.UUID | None, now: datetime, limit: int = 200) -> list[uuid.UUID]:
        """End conversations nobody has touched for a while. Returns the ones that now need a report."""
        stmt = select(TutorSession).where(
            TutorSession.status == "active",
            TutorSession.last_activity_at < now - timedelta(minutes=IDLE_MINUTES),
        )
        if user_id is not None:
            stmt = stmt.where(TutorSession.user_id == user_id)
        rows = (await self.db.execute(stmt.limit(limit).with_for_update(skip_locked=True))).scalars().all()
        queue = [r.id for r in rows if await self._finish(r, now, idle=True)]
        await self.db.commit()
        for session_id in queue:
            await self.jobs.enqueue_tutor_report(session_id)
        return queue

    async def _finish(self, ts: TutorSession, now: datetime, *, idle: bool = False) -> bool:
        """Close a conversation. True when feedback should now be made for it."""
        wants_report = should_report(ts.user_turns)
        ts.status = "abandoned" if idle and not wants_report else "ended"
        ts.ended_at = now
        ts.report_status = "pending" if wants_report else "none"
        ts.report_updated_at = now if wants_report else None
        practice = await self.db.get(PracticeSession, ts.session_id)
        if practice is not None:
            spoken_ms = (
                await self.db.execute(
                    select(func.coalesce(func.sum(ConversationMessage.duration_ms), 0)).where(
                        ConversationMessage.tutor_session_id == ts.id
                    )
                )
            ).scalar_one()
            practice.status = "abandoned" if ts.status == "abandoned" else "completed"
            practice.ended_at = now
            practice.duration_seconds = max(0, int((now - ts.started_at).total_seconds()))
            practice.speaking_seconds = int(spoken_ms) // 1000
        return wants_report

    # ---- reading --------------------------------------------------------------------------------
    async def get_session(self, user_id: uuid.UUID, session_id: uuid.UUID) -> dict[str, Any]:
        ts = await self._owned(user_id, session_id)
        view = self._session_view(ts, await self._messages(ts.id))
        await self.db.commit()
        return view

    async def list_sessions(self, user_id: uuid.UUID, limit: int = 30) -> list[dict[str, Any]]:
        rows = (
            (
                await self.db.execute(
                    select(TutorSession)
                    .where(TutorSession.user_id == user_id)
                    .order_by(TutorSession.started_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [self._session_view(r) for r in rows]

    async def delete_session(self, user_id: uuid.UUID, session_id: uuid.UUID) -> None:
        """Delete a whole conversation: messages, transcripts and feedback."""
        ts = await self._owned(user_id, session_id)
        await self.db.execute(delete(TranscriptRow).where(TranscriptRow.session_id == ts.session_id))
        await self.db.execute(delete(PracticeSession).where(PracticeSession.id == ts.session_id))
        await self.db.commit()

    # ---- ending ---------------------------------------------------------------------------------
    async def end_session(self, user_id: uuid.UUID, session_id: uuid.UUID) -> dict[str, Any]:
        ts = (
            await self.db.execute(
                select(TutorSession)
                .where(TutorSession.id == session_id, TutorSession.user_id == user_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if ts is None:
            raise NotFound("That conversation was not found.", code="tutor_session_not_found")
        queue = False
        if ts.status == "active":
            queue = await self._finish(ts, self.clock())
        await self.db.commit()
        if queue:
            await self.jobs.enqueue_tutor_report(ts.id)
        return await self.get_session(user_id, session_id)

    async def get_report(self, user_id: uuid.UUID, session_id: uuid.UUID) -> dict[str, Any]:
        ts = await self._owned(user_id, session_id)
        body: dict[str, Any] = {
            "session_id": str(ts.id),
            "status": ts.report_status,
            "session_status": ts.status,
            "report": ts.report if ts.report_status == "ready" else None,
            "error": None,
            "user_turns": ts.user_turns,
        }
        if ts.report_status == "failed":
            body["error"] = {"code": ts.report_error, "message": "The feedback could not be produced."}
        if ts.report_status == "none" and ts.status != "active":
            body["error"] = {
                "code": "too_short",
                "message": "That conversation was too short for written feedback. Try saying a bit more.",
            }
        await self.db.commit()
        return body

    # ---- one turn -------------------------------------------------------------------------------
    async def _active(self, user_id: uuid.UUID, session_id: uuid.UUID) -> TutorSession:
        ts = await self._owned(user_id, session_id)
        if ts.status != "active":
            raise Conflict("This conversation has ended.", code="session_ended")
        if ts.user_turns >= MAX_USER_TURNS:
            raise Conflict(
                f"A conversation can have up to {MAX_USER_TURNS} turns. End this one and start another.",
                code="turn_limit",
            )
        return ts

    async def send_text(self, user_id: uuid.UUID, session_id: uuid.UUID, text: str) -> dict[str, Any]:
        gateway = self._require_text()
        clean = text.strip()
        if not clean:
            raise AppError("Write something first.", code="empty_message", status_code=422)
        if len(clean) > MAX_TEXT_CHARS:
            raise AppError(
                f"Keep each message under {MAX_TEXT_CHARS} characters.",
                code="message_too_long",
                status_code=422,
            )
        ts = await self._active(user_id, session_id)
        return await self._turn(
            gateway, ts, clean, input_mode="text", duration_ms=None, transcript=None, speaking=None
        )

    async def send_audio(
        self, user_id: uuid.UUID, session_id: uuid.UUID, data: bytes, content_type: str | None
    ) -> dict[str, Any]:
        gateway = self._require_text()
        if self.stt is None:
            raise TutorUnavailable("Speaking to the tutor is not available yet. You can type instead.")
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
            raise TutorUnavailable("Recordings cannot be checked right now. You can type instead.") from None
        if duration_ms < MIN_AUDIO_MS:
            raise AppError("The recording is too short.", code="audio_too_short", status_code=422)
        if duration_ms > MAX_TURN_AUDIO_SECONDS * 1000:
            raise AppError(
                f"Keep each answer under {MAX_TURN_AUDIO_SECONDS} seconds.",
                code="audio_too_long",
                status_code=422,
            )

        ts = await self._active(user_id, session_id)
        seconds = speaking_seconds_for(duration_ms)
        source = f"tutor:{uuid.uuid4().hex}"
        async with self.factory() as quota_db:  # its own session: reserving commits
            await QuotaService(quota_db, self.clock).reserve(
                user_id, Feature.SPEAKING_SECONDS, seconds, source_type="tutor_turn", source_id=source
            )
        try:
            heard = await self._transcribe(ts, data, base_type(content_type), duration_ms, seconds)
            return await self._turn(
                gateway,
                ts,
                heard.text.strip(),
                input_mode="voice",
                duration_ms=duration_ms,
                transcript=heard,
                speaking=source,
            )
        except Exception:
            await self._give_back_speaking(source)
            raise

    async def _give_back_speaking(self, source: str) -> None:
        try:
            async with self.factory() as db:
                await QuotaService(db, self.clock).refund(
                    Feature.SPEAKING_SECONDS, source_type="tutor_turn", source_id=source
                )
        except Exception:
            log.exception("could not give back speaking seconds", extra={"source": source})

    async def _transcribe(
        self, ts: TutorSession, data: bytes, mime: str, duration_ms: int, seconds: int
    ) -> SpeechTranscript:
        assert self.stt is not None
        try:
            heard = await self.stt.transcribe(
                AudioInput(data=data, mime_type=mime, duration_ms=duration_ms),
                language_hint=_locale(ts.accent),
            )
        except ProviderError as exc:
            await log_speech_usage(
                self.factory,
                capability="stt",
                feature="tutor_turn",
                provider=exc.provider or self.stt.name,
                model=None,
                user_id=ts.user_id,
                audio_seconds=seconds,
                error_code=exc.code,
            )
            raise
        await log_speech_usage(
            self.factory,
            capability="stt",
            feature="tutor_turn",
            provider=heard.provider,
            model=heard.model,
            user_id=ts.user_id,
            audio_seconds=seconds,
        )
        if not heard.text.strip():
            raise AppError(
                "We could not hear anything in that recording. Check your microphone and try again.",
                code="no_speech",
                status_code=422,
            )
        return heard

    async def _turn(
        self,
        gateway: AIGateway,
        ts: TutorSession,
        learner_text: str,
        *,
        input_mode: str,
        duration_ms: int | None,
        transcript: SpeechTranscript | None,
        speaking: str | None,
    ) -> dict[str, Any]:
        messages = [Msg(m.seq, m.role, m.content) for m in await self._messages(ts.id)]
        history = render_history(recent_history(messages, ts.summarized_through), ts.summary)
        next_seq = (messages[-1].seq if messages else 0) + 1
        turns_before = ts.user_turns
        ids = (ts.id, ts.user_id, ts.session_id)
        await self.db.commit()  # do not hold a transaction open across the model call

        result = await tutor_ai.turn(
            gateway,
            user_id=ids[1],
            mode=ts.mode,
            level=ts.level,
            topic=ts.topic,
            feedback_mode=ts.feedback_mode,
            history=history,
            message=learner_text,
            charge=Feature.AI_TEXT_REQUESTS if speaking is None else None,
            source_id=f"tutor:{uuid.uuid4().hex}",
        )

        now = self.clock()
        try:
            fresh = (
                await self.db.execute(select(TutorSession).where(TutorSession.id == ids[0]).with_for_update())
            ).scalar_one()
            if fresh.status != "active" or fresh.user_turns != turns_before:
                raise Conflict(
                    "Another message arrived at the same time. Please try again.", code="turn_in_progress"
                )
            transcript_id = None
            if transcript is not None:
                row = TranscriptRow(
                    user_id=ids[1],
                    recording_id=None,
                    session_id=ids[2],
                    text=transcript.text,
                    words=[
                        {
                            "word": w.word,
                            "start_ms": w.start_ms,
                            "end_ms": w.end_ms,
                            "confidence": w.confidence,
                        }
                        for w in transcript.words
                    ],
                    language=transcript.language,
                    provider=transcript.provider,
                    model=transcript.model,
                )
                self.db.add(row)
                await self.db.flush()
                transcript_id = row.id
            user_message = ConversationMessage(
                tutor_session_id=ids[0],
                user_id=ids[1],
                seq=next_seq,
                role="user",
                content=learner_text,
                input_mode=input_mode,
                duration_ms=duration_ms,
                corrections=[
                    {"said": c.said, "better": c.better, "explanation": c.explanation, "category": c.category}
                    for c in result.corrections
                ],
                transcript_id=transcript_id,
            )
            reply = ConversationMessage(
                tutor_session_id=ids[0],
                user_id=ids[1],
                seq=next_seq + 1,
                role="assistant",
                content=result.reply,
                provider=result.provider,
                model=result.model,
            )
            self.db.add_all([user_message, reply])
            fresh.user_turns = turns_before + 1
            fresh.last_activity_at = now
            await self.db.flush()
            view = {
                "user_message": self._message_view(user_message),
                "reply": self._message_view(reply),
                "turns_left": max(0, MAX_USER_TURNS - fresh.user_turns),
                "dropped_corrections": result.dropped_corrections,
            }
            await self.db.commit()
        except IntegrityError:
            await self.db.rollback()
            raise Conflict(
                "Another message arrived at the same time. Please try again.", code="turn_in_progress"
            ) from None
        except Exception:
            await self.db.rollback()
            raise
        await record_activity(self.factory, ids[1], "tutor", now)
        if result.corrections:
            await ingest_mistakes(
                self.factory,
                ids[1],
                source="tutor",
                source_id=f"{ids[0]}:{next_seq}",
                items=[(c.category, c.said, c.better, c.explanation) for c in result.corrections],
            )
        await self._maybe_summarise(ids[0], ids[1])
        return view

    async def _maybe_summarise(self, session_id: uuid.UUID, user_id: uuid.UUID) -> None:
        """Fold old turns into the summary. Best effort: the conversation carries on if this fails."""
        try:
            ts = (
                await self.db.execute(select(TutorSession).where(TutorSession.id == session_id))
            ).scalar_one()
            messages = [Msg(m.seq, m.role, m.content) for m in await self._messages(session_id)]
            plan = plan_summary(messages, ts.summarized_through)
            if plan is None:
                await self.db.commit()
                return
            old, through = plan
            before, previous = ts.summarized_through, ts.summary
            await self.db.commit()
            assert self.gateway is not None
            summary = await tutor_ai.summarise(
                self.gateway,
                user_id=user_id,
                previous=previous,
                messages=render_history(old, None),
                source_id=f"tutor-summary:{session_id}:{through}",
            )
            await self.db.execute(
                update(TutorSession)
                .where(TutorSession.id == session_id, TutorSession.summarized_through == before)
                .values(summary=summary, summarized_through=through)
            )
            await self.db.commit()
        except Exception:
            await self.db.rollback()
            log.warning(
                "could not summarise a conversation", exc_info=True, extra={"session_id": str(session_id)}
            )

    # ---- reading the tutor's reply aloud --------------------------------------------------------
    async def speech(self, user_id: uuid.UUID, session_id: uuid.UUID, seq: int) -> tuple[bytes, str]:
        if self.tts is None:
            raise TutorUnavailable("The tutor's voice is not available yet. You can read the reply instead.")
        ts = await self._owned(user_id, session_id)
        message = (
            await self.db.execute(
                select(ConversationMessage).where(
                    ConversationMessage.tutor_session_id == ts.id, ConversationMessage.seq == seq
                )
            )
        ).scalar_one_or_none()
        if message is None or message.role != "assistant":
            raise NotFound("That message was not found.", code="message_not_found")
        prefs = (
            await self.db.execute(select(UserPreference).where(UserPreference.user_id == user_id))
        ).scalar_one_or_none()
        voice = (
            (prefs.tts_voice if prefs and prefs.tts_voice else None) or self.settings.openai_tts_voice or ""
        )
        accent, text = _locale(ts.accent), message.content
        await self.db.commit()
        rule = self.settings.rl_tutor_speech
        hit = await self.limiter.hit(f"tutor-speech:{user_id}", rule[0], rule[1])
        if not hit.allowed:
            raise TooManyRequests(
                "You have played a lot of replies. Please wait a little.",
                headers={"Retry-After": str(hit.retry_after_seconds)},
            )
        try:
            audio = await self.tts.synthesize(text, voice=voice, locale=accent)
        except ProviderError as exc:
            await log_speech_usage(
                self.factory,
                capability="tts",
                feature="tutor_speech",
                provider=exc.provider or self.tts.name,
                model=self.settings.openai_tts_model,
                user_id=user_id,
                characters=len(text),
                error_code=exc.code,
            )
            raise
        await log_speech_usage(
            self.factory,
            capability="tts",
            feature="tutor_speech",
            provider=self.tts.name,
            model=self.settings.openai_tts_model,
            user_id=user_id,
            characters=len(text),
        )
        return audio.data, audio.mime_type

    # ---- background work ------------------------------------------------------------------------
    async def sweep(self, limit: int = 200) -> dict[str, int]:
        """End idle conversations, and queue feedback that was never queued or got stuck."""
        now = self.clock()
        ended = await self._end_idle(None, now, limit)
        await self.db.execute(
            update(TutorSession)
            .where(
                TutorSession.report_status == "processing",
                TutorSession.report_updated_at < now - timedelta(minutes=15),
            )
            .values(report_status="pending", report_updated_at=now)
        )
        await self.db.commit()
        waiting = (
            (
                await self.db.execute(
                    select(TutorSession.id)
                    .where(
                        TutorSession.report_status == "pending",
                        TutorSession.report_updated_at < now - timedelta(minutes=2),
                    )
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        for session_id in waiting:
            await self.jobs.enqueue_tutor_report(session_id)
        return {"ended": len(ended), "requeued": len(waiting)}


class RetryTutorReport(Exception):
    """The job should run again later. The session has been put back in the waiting state."""


class TutorReportService:
    """Makes the end-of-session feedback. Safe to run twice for the same session."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        gateway: AIGateway,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.factory, self.gateway, self.clock = session_factory, gateway, clock

    async def run(self, session_id: uuid.UUID, *, last_attempt: bool) -> str:
        """Returns "ready", "failed" or "skipped". Raises RetryTutorReport when the job should run again."""
        async with self.factory() as db:
            claimed = (
                await db.execute(
                    update(TutorSession)
                    .where(TutorSession.id == session_id, TutorSession.report_status == "pending")
                    .values(
                        report_status="processing",
                        report_updated_at=self.clock(),
                        report_attempts=TutorSession.report_attempts + 1,
                    )
                    .returning(TutorSession.id)
                )
            ).scalar_one_or_none()
            await db.commit()
        if claimed is None:
            return "skipped"
        try:
            report = await self._make(session_id)
        except Exception as exc:
            code = exc.code if isinstance(exc, (ProviderError, AppError)) else "internal_error"
            retry = not isinstance(exc, _NOT_WORTH_RETRYING + (AppError,))
            if not isinstance(exc, (ProviderError, AppError)):
                log.exception("tutor feedback failed unexpectedly")
            async with self.factory() as db:
                if retry and not last_attempt:
                    values: dict[str, Any] = {"report_status": "pending"}
                else:
                    values = {"report_status": "failed", "report_error": code[:60]}
                await db.execute(
                    update(TutorSession)
                    .where(TutorSession.id == session_id)
                    .values(report_updated_at=self.clock(), **values)
                )
                await db.commit()
            if retry and not last_attempt:
                raise RetryTutorReport(code) from exc
            return "failed"
        async with self.factory() as db:
            await db.execute(
                update(TutorSession)
                .where(TutorSession.id == session_id)
                .values(
                    report_status="ready", report=report, report_error=None, report_updated_at=self.clock()
                )
            )
            await db.commit()
        return "ready"

    async def _make(self, session_id: uuid.UUID) -> dict[str, Any]:
        async with self.factory() as db:
            ts = (await db.execute(select(TutorSession).where(TutorSession.id == session_id))).scalar_one()
            rows = (
                (
                    await db.execute(
                        select(ConversationMessage)
                        .where(ConversationMessage.tutor_session_id == session_id)
                        .order_by(ConversationMessage.seq)
                    )
                )
                .scalars()
                .all()
            )
            mode, level, topic, user_id = ts.mode, ts.level, ts.topic, ts.user_id
            feedback_mode = ts.feedback_mode
            conversation = "\n".join(
                f"{'LEARNER' if m.role == 'user' else 'TUTOR'}: {m.content}" for m in rows
            )
            learner_text = "\n".join(m.content for m in rows if m.role == "user")
        checked, provider, model = await tutor_ai.session_report(
            self.gateway,
            user_id=user_id,
            mode=mode,
            level=level,
            topic=topic,
            conversation=conversation,
            learner_text=learner_text,
            source_id=f"tutor-report:{session_id}",
        )
        r = checked.report
        if feedback_mode == "natural":
            # Instant-mode sessions already saved their mistakes turn by turn, so only these are new.
            await ingest_mistakes(
                self.factory,
                user_id,
                source="tutor",
                source_id=f"{session_id}:report",
                items=[(e.category, e.said, e.better, e.explanation) for e in r.recurring_errors],
            )
        return {
            "disclaimer": DISCLAIMER,
            "summary": r.summary,
            "strengths": list(r.strengths),
            "recurring_errors": [e.model_dump() for e in r.recurring_errors],
            "vocabulary_suggestions": [e.model_dump() for e in r.vocabulary_suggestions],
            "useful_phrases": list(r.useful_phrases),
            "next_steps": [s.model_dump() for s in r.next_steps],
            "encouragement": r.encouragement,
            "examples_dropped": checked.dropped,
            "provider": provider,
            "model": model,
            "prompt_version": f"{tutor_ai.REPORT.id}@v{tutor_ai.REPORT.version}",
        }
