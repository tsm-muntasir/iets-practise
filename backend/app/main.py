"""Application factory."""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.ai.factory import build_llm
from app.ai.gateway import AIGateway
from app.api.deps import AppState
from app.api.v1 import admin, analytics, auth, billing, health, ielts, learning, public, tutor, usage, users
from app.core.config import Settings, get_settings
from app.core.db import create_engine, create_session_factory
from app.core.errors import AppError, error_body, map_provider_error
from app.core.kv import RedisKeyValueStore
from app.core.logging import configure_logging
from app.core.provider_errors import ProviderError
from app.core.provider_status import ProviderState, evaluate_all
from app.core.rate_limit import RedisRateLimiter
from app.middleware.request_context import RequestContextMiddleware
from app.payments.factory import build_stripe
from app.services.email import build_email_sender
from app.speech.factory import build_stt, build_tts
from app.storage.factory import build_storage
from app.tasks.jobs import CeleryJobQueue

log = logging.getLogger("app")


def create_app(settings: Settings | None = None, state: AppState | None = None) -> FastAPI:
    """`state` lets tests inject in-memory infrastructure. Production builds it in the lifespan."""
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.json_logs)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        closers: list[Callable[[], Awaitable[None]]] = []
        if state is None:
            engine = create_engine(settings.database_url)
            redis = Redis.from_url(settings.redis_url)
            http = httpx.AsyncClient()
            factory = create_session_factory(engine)
            app.state.app_state = AppState(
                settings=settings,
                session_factory=factory,
                limiter=RedisRateLimiter(redis),
                kv=RedisKeyValueStore(redis),
                email=build_email_sender(settings),
                http=http,
                gateway=AIGateway(session_factory=factory, llm=build_llm(settings, http)),
                stt=build_stt(settings, http),
                tts=build_tts(settings, http),
                storage=build_storage(settings),
                stripe=build_stripe(settings, http),
                jobs=CeleryJobQueue(),
            )
            closers = [http.aclose, redis.aclose, engine.dispose]
        for status in evaluate_all(settings.provider_settings(), settings.app_env).values():
            level = logging.INFO if status.state is ProviderState.CONFIGURED else logging.WARNING
            log.log(level, "provider status", extra=status.public_dict())
        yield
        for close in closers:
            await close()

    docs_enabled = not settings.is_production_like
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs_enabled else None,
    )

    if state is not None:
        app.state.app_state = state  # available immediately, so tests need not run the lifespan

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Requested-With",
            "X-Request-ID",
            "Idempotency-Key",
        ],
        expose_headers=["X-Request-ID", "Retry-After"],
        max_age=600,
    )
    app.add_middleware(RequestContextMiddleware, hsts=settings.cookie_secure)

    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            error_body(exc.code, exc.message, exc.details), status_code=exc.status_code, headers=exc.headers
        )

    @app.exception_handler(ProviderError)
    async def _provider_error(_: Request, exc: ProviderError) -> JSONResponse:
        # Vendor error text can echo request details. The gateway logs it, and clients never see it.
        status_code, code, message = map_provider_error(exc)
        headers = {"Retry-After": str(int(exc.retry_after))} if exc.retry_after else None
        return JSONResponse(error_body(code, message), status_code=status_code, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Do not echo `input`: it can contain a password.
        fields = [
            {
                "field": ".".join(str(p) for p in err["loc"] if p != "body"),
                "message": err["msg"],
                "type": err["type"],
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            error_body("validation_error", "Some fields are invalid.", {"fields": fields}), status_code=422
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return JSONResponse(
            error_body(code, str(exc.detail)), status_code=exc.status_code, headers=exc.headers
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return JSONResponse(
            error_body("internal_error", "Something went wrong on our side."), status_code=500
        )

    app.include_router(health.router)
    prefix = "/api/v1"
    app.include_router(auth.router, prefix=prefix)
    app.include_router(users.router, prefix=prefix)
    app.include_router(admin.router, prefix=prefix)
    app.include_router(public.router, prefix=prefix)
    app.include_router(usage.router, prefix=prefix)
    app.include_router(ielts.router, prefix=prefix)
    app.include_router(tutor.router, prefix=prefix)
    app.include_router(analytics.router, prefix=prefix)
    app.include_router(billing.router, prefix=prefix)
    app.include_router(billing.webhooks, prefix=prefix)
    app.include_router(learning.vocabulary, prefix=prefix)
    app.include_router(learning.grammar, prefix=prefix)
    app.include_router(learning.practice, prefix=prefix)
    return app


def app_factory() -> FastAPI:
    """Entry point for `uvicorn app.main:app_factory --factory`."""
    return create_app()
