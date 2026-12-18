"""FastAPI dependencies: database session, client info, authentication, authorisation, CSRF."""

from collections.abc import AsyncIterator, Callable, Coroutine
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Any

import httpx
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai.gateway import AIGateway
from app.core.config import Settings
from app.core.db import session_scope
from app.core.errors import AppError, Forbidden, TooManyRequests, Unauthorized
from app.core.kv import KeyValueStore
from app.core.logging import user_id_var
from app.core.net import resolve_client_ip
from app.core.rate_limit import RateLimiter
from app.core.security import decode_access_token
from app.models.identity import User
from app.payments.interfaces import PaymentProvider
from app.repositories.users import UserRepository
from app.services.analytics_service import AnalyticsService
from app.services.auth_service import AuthService, ClientInfo
from app.services.email import EmailSender
from app.services.exam_service import AudioProbe, ExamService
from app.services.google_oauth import IdTokenVerifier, verify_google_id_token
from app.services.grammar_service import GrammarService
from app.services.practice_service import PracticeService
from app.services.quota_service import utcnow
from app.services.subscription_service import SubscriptionService
from app.services.tutor_service import TutorService
from app.services.user_service import UserService
from app.services.vocabulary_service import VocabularyService
from app.speech.interfaces import SpeechToTextProvider, TextToSpeechProvider
from app.speech.probe import measure_duration_ms
from app.storage.interfaces import ObjectStorage
from app.tasks.jobs import CeleryJobQueue, JobQueue

_bearer = HTTPBearer(auto_error=False)


@dataclass
class AppState:
    settings: Settings
    session_factory: async_sessionmaker[AsyncSession]
    limiter: RateLimiter
    kv: KeyValueStore
    email: EmailSender
    http: httpx.AsyncClient
    google_id_token_verifier: IdTokenVerifier = verify_google_id_token
    gateway: AIGateway | None = None
    stt: SpeechToTextProvider | None = None
    tts: TextToSpeechProvider | None = None
    storage: ObjectStorage | None = None
    stripe: PaymentProvider | None = None
    jobs: JobQueue = field(default_factory=CeleryJobQueue)
    probe: AudioProbe = measure_duration_ms
    # Tests replace this to move time. Production uses the real clock.
    clock: Callable[[], datetime] = utcnow


def get_state(request: Request) -> AppState:
    return request.app.state.app_state  # type: ignore[no-any-return]


State = Annotated[AppState, Depends(get_state)]


async def get_db(state: State) -> AsyncIterator[AsyncSession]:
    async for session in session_scope(state.session_factory):
        yield session


Db = Annotated[AsyncSession, Depends(get_db)]


def get_client_info(request: Request, state: State) -> ClientInfo:
    ip = resolve_client_ip(
        request.client.host if request.client else None,
        request.headers.get("x-forwarded-for"),
        state.settings.trusted_proxy_count,
    )
    return ClientInfo(ip=ip, user_agent=request.headers.get("user-agent"))


Client = Annotated[ClientInfo, Depends(get_client_info)]


def get_auth_service(db: Db, state: State) -> AuthService:
    return AuthService(db, state.settings, state.email, state.limiter)


def get_user_service(db: Db) -> UserService:
    return UserService(db)


def get_exam_service(db: Db, state: State) -> ExamService:
    return ExamService(
        db,
        settings=state.settings,
        gateway=state.gateway,
        stt=state.stt,
        storage=state.storage,
        jobs=state.jobs,
        probe=state.probe,
        clock=state.clock,
    )


def get_tutor_service(db: Db, state: State) -> TutorService:
    return TutorService(
        db,
        session_factory=state.session_factory,
        settings=state.settings,
        gateway=state.gateway,
        stt=state.stt,
        tts=state.tts,
        jobs=state.jobs,
        limiter=state.limiter,
        probe=state.probe,
        clock=state.clock,
    )


def get_vocabulary_service(db: Db, state: State) -> VocabularyService:
    return VocabularyService(
        db, session_factory=state.session_factory, gateway=state.gateway, clock=state.clock
    )


def get_grammar_service(db: Db, state: State) -> GrammarService:
    return GrammarService(db, session_factory=state.session_factory, gateway=state.gateway, clock=state.clock)


def get_practice_service(db: Db, state: State) -> PracticeService:
    return PracticeService(db, session_factory=state.session_factory, clock=state.clock)


def get_analytics_service(db: Db, state: State) -> AnalyticsService:
    return AnalyticsService(db, session_factory=state.session_factory, clock=state.clock)


def get_subscription_service(db: Db, state: State) -> SubscriptionService:
    return SubscriptionService(db, settings=state.settings, stripe=state.stripe, clock=state.clock)


SubscriptionSvc = Annotated[SubscriptionService, Depends(get_subscription_service)]
AnalyticsSvc = Annotated[AnalyticsService, Depends(get_analytics_service)]
VocabularySvc = Annotated[VocabularyService, Depends(get_vocabulary_service)]
GrammarSvc = Annotated[GrammarService, Depends(get_grammar_service)]
PracticeSvc = Annotated[PracticeService, Depends(get_practice_service)]
TutorSvc = Annotated[TutorService, Depends(get_tutor_service)]
ExamSvc = Annotated[ExamService, Depends(get_exam_service)]
AuthSvc = Annotated[AuthService, Depends(get_auth_service)]
UserSvc = Annotated[UserService, Depends(get_user_service)]


async def get_current_user(
    db: Db,
    state: State,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    if credentials is None:
        raise Unauthorized(
            "Authentication required.", code="not_authenticated", headers={"WWW-Authenticate": "Bearer"}
        )
    user_id = decode_access_token(
        credentials.credentials, secret=state.settings.secret_key.get_secret_value()
    )
    user = await UserRepository(db).get(user_id)
    if user is None:
        raise Unauthorized("Invalid credentials.", code="invalid_token")
    if user.status == "suspended":
        raise Forbidden("This account has been suspended.", code="account_suspended")
    if user.status != "active":
        raise Forbidden("This account is not available.", code="account_unavailable")
    user_id_var.set(str(user.id))
    rule = state.settings.rl_api_user
    result = await state.limiter.hit(f"api:user:{user.id}", rule[0], rule[1])
    if not result.allowed:
        raise TooManyRequests("Too many requests.", headers={"Retry-After": str(result.retry_after_seconds)})
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_verified_email(user: CurrentUser) -> User:
    """For features that cost money to serve (AI, speech). Registration alone is not enough."""
    if user.email_verified_at is None:
        raise Forbidden("Please verify your email address first.", code="email_not_verified")
    return user


VerifiedUser = Annotated[User, Depends(require_verified_email)]


def require_permission(code: str) -> Callable[..., Coroutine[Any, Any, User]]:
    """Router-level guard. Authorisation is decided from the database, never from the client."""

    async def _guard(user: CurrentUser, db: Db) -> User:
        if not await UserRepository(db).has_permission(user.id, code):
            # 403 (not 404) here because the route exists for everyone. Nothing about the data leaks.
            raise Forbidden("You do not have permission to do this.", code="forbidden")
        return user

    return _guard


def csrf_guard(request: Request, state: State) -> None:
    """Protects the cookie-authenticated endpoints (refresh, logout).

    Browsers cannot attach a custom header on a cross-site form post, and a cross-site fetch
    with a custom header is blocked by CORS preflight because only our origins are allowed.
    The Origin check is an extra layer for browsers that send it.
    """
    if request.headers.get("x-requested-with") != "XMLHttpRequest":
        raise AppError("Missing required header.", code="csrf_header_missing", status_code=403)
    origin = request.headers.get("origin")
    if origin and origin not in state.settings.cors_origins:
        raise AppError("Origin not allowed.", code="csrf_origin_rejected", status_code=403)
