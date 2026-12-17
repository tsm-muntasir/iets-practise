"""Account controls: change password, request and cancel deletion, export personal data, and purge.

Design notes (see docs/DATA_CONTROLS.md)
- Deletion is two-step. A request marks the account `pending_deletion`, ends every session and
  emails a cancel link. After the grace period a scheduled job deletes the user row, which cascades
  to everything the user owns. Payments and audit rows survive without a user reference.
- Sensitive actions re-check the password when the account has one. Accounts created with Google
  only have no password, and for them the short-lived access token is the proof of identity.
- The export is returned directly as JSON. It includes mock test transcripts and reports but not the audio
  files. Adding the audio means a background job that produces a ZIP in private storage.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, TooManyRequests, Unauthorized
from app.core.password_policy import validate_password
from app.core.rate_limit import RateLimiter
from app.core.security import hash_password, verify_password
from app.core.tokens import hash_token
from app.models.identity import AuditLog, AuthSession, AuthToken, OAuthAccount, User
from app.models.learning import GrammarError, PracticeActivity, UserVocabulary
from app.models.practice import IeltsMockTest, IeltsTestTurn, SpeakingEvaluation, SpeakingRecording
from app.models.practice import Transcript as TranscriptRow
from app.models.tutor import ConversationMessage, TutorSession
from app.repositories.users import AuthRepository, UserRepository
from app.services.auth_service import ClientInfo
from app.services.email import (
    EmailSender,
    deletion_requested_email,
    password_changed_email,
)
from app.storage.interfaces import ObjectStorage, StorageError

log = logging.getLogger(__name__)
EXPORT_FORMAT_VERSION = 1
EXPIRED_SESSION_RETENTION = timedelta(days=30)
USED_TOKEN_RETENTION = timedelta(days=7)


def utcnow() -> datetime:
    return datetime.now(UTC)


class AccountService:
    def __init__(
        self,
        db: AsyncSession,
        settings: Settings,
        email: EmailSender,
        limiter: RateLimiter,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.db, self.s, self.email, self.limiter, self.clock = db, settings, email, limiter, clock
        self.users = UserRepository(db)
        self.auth = AuthRepository(db)

    async def _limit(self, key: str, rule: tuple[int, int]) -> None:
        result = await self.limiter.hit(key, rule[0], rule[1])
        if not result.allowed:
            raise TooManyRequests(
                "Too many attempts. Please wait and try again.",
                headers={"Retry-After": str(result.retry_after_seconds)},
                details={"retry_after_seconds": result.retry_after_seconds},
            )

    async def _require_password(self, user: User, password: str | None) -> None:
        """Re-authenticate for a sensitive action. Accounts without a password skip this."""
        if user.password_hash is None:
            return
        valid, _ = await verify_password(password or "", user.password_hash)
        if not valid:
            raise Unauthorized("That password is not correct.", code="invalid_password")

    # ---- change password -----------------------------------------------------------------------
    async def change_password(
        self,
        user: User,
        current_password: str,
        new_password: str,
        current_refresh_token: str | None,
        client: ClientInfo,
    ) -> int:
        """Returns how many other sessions were ended."""
        await self._limit(f"acct:{user.id}", self.s.rl_account_actions)
        if user.password_hash is None:
            raise AppError(
                "This account signs in with Google and has no password. Use 'Forgot password' to create one.",
                code="no_password",
                status_code=400,
            )
        await self._require_password(user, current_password)
        profile = await self.users.get_profile(user.id)
        problems = validate_password(
            new_password, email=user.email, full_name=profile.full_name if profile else None
        )
        if problems:
            raise AppError(
                "Choose a stronger password.",
                code="weak_password",
                status_code=422,
                details={"problems": problems},
            )
        if new_password == current_password:
            raise AppError(
                "Choose a password you have not used just now.", code="password_unchanged", status_code=422
            )
        now = self.clock()
        user.password_hash = await hash_password(new_password)
        keep = hash_token(current_refresh_token) if current_refresh_token else None
        ended = await self.auth.revoke_others(user.id, keep, now, "password_changed")
        self.auth.add_audit(
            action="account.password_changed",
            actor_user_id=user.id,
            ip=client.ip,
            meta={"sessions_ended": ended},
        )
        await self.db.commit()
        await self.email.send(password_changed_email(self.s, user.email))
        return ended

    # ---- deletion ------------------------------------------------------------------------------
    async def request_deletion(self, user: User, password: str | None, client: ClientInfo) -> datetime:
        """Schedule deletion. Returns when the account will be permanently deleted."""
        await self._limit(f"acct:{user.id}", self.s.rl_account_actions)
        await self._require_password(user, password)
        now = self.clock()
        days = self.s.deletion_grace_days
        scheduled = now + timedelta(days=days)
        user.status = "pending_deletion"
        user.deletion_scheduled_at = scheduled
        await self.auth.revoke_all_for_user(user.id, now, "deletion_requested")
        raw = await self.auth.issue_token(user.id, "cancel_deletion", timedelta(days=days), now)
        self.auth.add_audit(
            action="account.deletion_requested",
            actor_user_id=user.id,
            ip=client.ip,
            meta={"scheduled_for": scheduled.isoformat()},
        )
        await self.db.commit()
        await self.email.send(deletion_requested_email(self.s, user.email, raw, days))
        return scheduled

    async def cancel_deletion(self, token: str, client: ClientInfo) -> None:
        await self._limit(f"cancel-del:ip:{client.ip}", self.s.rl_email_flow_ip)
        now = self.clock()
        user_id = await self.auth.consume_token(hash_token(token), "cancel_deletion", now)
        if user_id is None:
            await self.db.rollback()
            raise AppError("This link is invalid or has expired.", code="invalid_token", status_code=400)
        user = await self.users.get(user_id)
        if user is None or user.status != "pending_deletion":
            await self.db.rollback()
            raise AppError("This account is not scheduled for deletion.", code="not_pending", status_code=400)
        user.status = "active"
        user.deletion_scheduled_at = None
        self.auth.add_audit(action="account.deletion_cancelled", actor_user_id=user.id, ip=client.ip)
        await self.db.commit()

    # ---- export --------------------------------------------------------------------------------
    async def _export_mock_tests(
        self, user_id: uuid.UUID, iso: Callable[[datetime | None], str | None]
    ) -> list[dict[str, Any]]:
        tests = (
            (
                await self.db.execute(
                    select(IeltsMockTest)
                    .where(IeltsMockTest.user_id == user_id)
                    .order_by(IeltsMockTest.started_at)
                    .limit(1000)
                )
            )
            .scalars()
            .all()
        )
        out: list[dict[str, Any]] = []
        for test in tests:
            turns = (
                await self.db.execute(
                    select(IeltsTestTurn, TranscriptRow.text)
                    .outerjoin(TranscriptRow, TranscriptRow.id == IeltsTestTurn.transcript_id)
                    .where(IeltsTestTurn.test_id == test.id)
                    .order_by(IeltsTestTurn.seq)
                )
            ).all()
            evaluation = (
                await self.db.execute(select(SpeakingEvaluation).where(SpeakingEvaluation.test_id == test.id))
            ).scalar_one_or_none()
            out.append(
                {
                    "id": str(test.id),
                    "started_at": iso(test.started_at),
                    "phase": test.phase,
                    "module": test.module,
                    "accent": test.accent,
                    "part2_notes": test.prep_notes,
                    "questions_and_answers": [
                        {"part": t.part, "question": t.question_text, "status": t.status, "transcript": text}
                        for t, text in turns
                    ],
                    "evaluation": None
                    if evaluation is None
                    else {
                        "overall_band": str(evaluation.overall_band)
                        if evaluation.overall_band is not None
                        else None,
                        "overall_basis": evaluation.overall_basis,
                        "is_estimate": evaluation.is_estimate,
                        "rubric_version": evaluation.rubric_version,
                        "scoring_method": evaluation.scoring_method,
                        "report": evaluation.report,
                    },
                }
            )
        return out

    async def _export_vocabulary(
        self, user_id: uuid.UUID, iso: Callable[[datetime | None], str | None]
    ) -> list[dict[str, Any]]:
        rows = (
            (
                await self.db.execute(
                    select(UserVocabulary)
                    .where(UserVocabulary.user_id == user_id)
                    .order_by(UserVocabulary.created_at)
                )
            )
            .scalars()
            .all()
        )
        return [
            {
                "word": r.word,
                "definition": r.definition,
                "example": r.example,
                "source": r.source,
                "status": r.status,
                "interval_days": r.interval_days,
                "due_at": iso(r.due_at),
                "added_at": iso(r.created_at),
            }
            for r in rows
        ]

    async def _export_grammar(
        self, user_id: uuid.UUID, iso: Callable[[datetime | None], str | None]
    ) -> list[dict[str, Any]]:
        rows = (
            (
                await self.db.execute(
                    select(GrammarError)
                    .where(GrammarError.user_id == user_id)
                    .order_by(GrammarError.created_at)
                    .limit(5000)
                )
            )
            .scalars()
            .all()
        )
        return [
            {
                "category": r.category,
                "said": r.said,
                "better": r.better,
                "explanation": r.explanation,
                "source": r.source,
                "at": iso(r.created_at),
            }
            for r in rows
        ]

    async def _export_activity(self, user_id: uuid.UUID) -> list[dict[str, Any]]:
        rows = (
            await self.db.execute(
                select(PracticeActivity.day, PracticeActivity.kind, PracticeActivity.count)
                .where(PracticeActivity.user_id == user_id)
                .order_by(PracticeActivity.day)
            )
        ).all()
        return [{"day": d.isoformat(), "kind": k, "count": c} for d, k, c in rows]

    async def _export_tutor(
        self, user_id: uuid.UUID, iso: Callable[[datetime | None], str | None]
    ) -> list[dict[str, Any]]:
        sessions = (
            (
                await self.db.execute(
                    select(TutorSession)
                    .where(TutorSession.user_id == user_id)
                    .order_by(TutorSession.started_at)
                    .limit(1000)
                )
            )
            .scalars()
            .all()
        )
        out: list[dict[str, Any]] = []
        for ts in sessions:
            messages = (
                (
                    await self.db.execute(
                        select(ConversationMessage)
                        .where(ConversationMessage.tutor_session_id == ts.id)
                        .order_by(ConversationMessage.seq)
                    )
                )
                .scalars()
                .all()
            )
            out.append(
                {
                    "id": str(ts.id),
                    "started_at": iso(ts.started_at),
                    "mode": ts.mode,
                    "topic": ts.topic,
                    "level": ts.level,
                    "feedback_mode": ts.feedback_mode,
                    "status": ts.status,
                    "messages": [
                        {
                            "role": m.role,
                            "content": m.content,
                            "input_mode": m.input_mode,
                            "corrections": m.corrections,
                        }
                        for m in messages
                    ],
                    "feedback_report": ts.report,
                }
            )
        return out

    async def export_data(self, user: User, client: ClientInfo) -> dict[str, Any]:
        await self._limit(f"export:{user.id}", self.s.rl_export_user)
        profile = await self.users.get_profile(user.id)
        prefs = await self.users.get_preferences(user.id)
        goals = await self.users.list_goals(user.id)
        roles = await self.users.role_names(user.id)
        sessions = (
            await self.db.execute(
                select(AuthSession).where(AuthSession.user_id == user.id).order_by(AuthSession.created_at)
            )
        ).scalars()
        oauth = (await self.db.execute(select(OAuthAccount).where(OAuthAccount.user_id == user.id))).scalars()
        audit = (
            await self.db.execute(
                select(AuditLog).where(AuditLog.actor_user_id == user.id).order_by(AuditLog.id).limit(5000)
            )
        ).scalars()

        def iso(value: datetime | None) -> str | None:
            return value.isoformat() if value else None

        self.auth.add_audit(action="account.data_exported", actor_user_id=user.id, ip=client.ip)
        await self.db.commit()
        return {
            "export_format_version": EXPORT_FORMAT_VERSION,
            "generated_at": self.clock().isoformat(),
            "account": {
                "id": str(user.id),
                "email": user.email,
                "email_verified_at": iso(user.email_verified_at),
                "status": user.status,
                "created_at": iso(user.created_at),
                "last_login_at": iso(user.last_login_at),
                "terms_accepted_at": iso(user.terms_accepted_at),
                "terms_version": user.terms_version,
                "age_confirmed_at": iso(user.age_confirmed_at),
                "has_password": user.password_hash is not None,
                "roles": roles,
                "linked_sign_in_providers": [
                    {"provider": o.provider, "email": o.email, "linked_at": iso(o.created_at)} for o in oauth
                ],
            },
            "profile": None
            if profile is None
            else {
                "full_name": profile.full_name,
                "native_language": profile.native_language,
                "country": profile.country,
                "timezone": profile.timezone,
                "current_level": profile.current_level,
                "ielts_status": profile.ielts_status,
                "ielts_module": profile.ielts_module,
                "target_band": str(profile.target_band) if profile.target_band is not None else None,
                "exam_date": profile.exam_date.isoformat() if profile.exam_date else None,
                "daily_minutes": profile.daily_minutes,
                "onboarding_completed_at": iso(profile.onboarding_completed_at),
            },
            "preferences": None
            if prefs is None
            else {
                "accent": prefs.accent,
                "tts_voice": prefs.tts_voice,
                "feedback_mode": prefs.feedback_mode,
                "recording_retention_days": prefs.recording_retention_days,
                "email_reminders": prefs.email_reminders,
                "reminder_time": prefs.reminder_time.isoformat() if prefs.reminder_time else None,
            },
            "learning_goals": sorted(g.goal_type for g in goals),
            # Login history. Token values are never included, only when and from where.
            "login_sessions": [
                {
                    "created_at": iso(x.created_at),
                    "last_used_at": iso(x.last_used_at),
                    "ip": x.ip,
                    "user_agent": x.user_agent,
                    "ended": x.revoked_at is not None,
                }
                for x in sessions
            ],
            "activity_log": [{"at": iso(a.created_at), "action": a.action, "ip": a.ip} for a in audit],
            "ielts_mock_tests": await self._export_mock_tests(user.id, iso),
            "tutor_conversations": await self._export_tutor(user.id, iso),
            "vocabulary": await self._export_vocabulary(user.id, iso),
            "grammar_mistakes": await self._export_grammar(user.id, iso),
            "practice_days": await self._export_activity(user.id),
            "not_included_yet": [
                "the audio files of your recordings (transcripts and scores are included)",
                "progress charts (not built yet)",
                "payment records (not available yet)",
            ],
        }


async def purge_due_deletions(db: AsyncSession, now: datetime, storage: ObjectStorage | None = None) -> int:
    """Permanently delete accounts whose grace period has ended. Returns how many were deleted.

    The user's recording files are removed from storage first. If any file cannot be removed, or there
    are files and no storage is configured, that account is left alone and tried again on the next run:
    deleting the row first would leave the files behind with no owner to find them.

    Deleting the user row cascades to everything the user owns. Payments, subscriptions and audit
    rows keep existing without a user reference (ON DELETE SET NULL).
    """
    due = (
        (
            await db.execute(
                select(User.id).where(User.status == "pending_deletion", User.deletion_scheduled_at <= now)
            )
        )
        .scalars()
        .all()
    )
    deleted = 0
    for user_id in due:
        keys = (
            (
                await db.execute(
                    select(SpeakingRecording.storage_key).where(
                        SpeakingRecording.user_id == user_id, SpeakingRecording.storage_key.is_not(None)
                    )
                )
            )
            .scalars()
            .all()
        )
        if keys and storage is None:
            log.error("cannot delete account: it has recordings and no storage is configured")
            continue
        try:
            for key in keys:
                assert storage is not None and key is not None
                await storage.delete(key)
        except StorageError:
            log.exception("could not delete a recording file, the account will be tried again")
            continue
        await db.execute(delete(User).where(User.id == user_id))
        # The user ID is a random identifier, not personal data once the account is gone.
        db.add(AuditLog(action="account.deleted", entity_type="user", entity_id=str(user_id), meta={}))
        await db.commit()  # one account at a time, so one failure cannot undo the others
        deleted += 1
    return deleted


async def purge_expired_auth_rows(db: AsyncSession, now: datetime) -> dict[str, int]:
    """Housekeeping: drop long-expired login sessions and used or expired one-time tokens."""
    sessions = await db.execute(
        delete(AuthSession).where(AuthSession.expires_at < now - EXPIRED_SESSION_RETENTION)
    )
    tokens = await db.execute(
        delete(AuthToken).where(
            (AuthToken.expires_at < now - USED_TOKEN_RETENTION)
            | (AuthToken.used_at < now - USED_TOKEN_RETENTION)
        )
    )
    await db.commit()
    return {"sessions": sessions.rowcount or 0, "tokens": tokens.rowcount or 0}  # type: ignore[attr-defined]
