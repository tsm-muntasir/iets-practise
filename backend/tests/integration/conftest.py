"""Integration fixtures: a PostgreSQL schema rebuilt from migrations, and an HTTP client wired to the
real application with in-memory rate limiting and a capturing email sender."""

import os
import re
import subprocess
import sys
from collections.abc import AsyncIterator

import httpx
import pytest
import pytest_asyncio
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from tests.conftest import BACKEND_DIR, TEST_DATABASE_URL


def _reseed_question_bank(sync_connection) -> None:  # noqa: ANN001
    import importlib.util

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    path = BACKEND_DIR / "migrations" / "versions" / "0006_seed_ielts_content.py"
    spec = importlib.util.spec_from_file_location("seed_ielts_content", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with Operations.context(MigrationContext.configure(sync_connection)):
        module.upgrade()


@pytest.fixture(scope="session")
def migrated_database() -> str:
    """Rebuild the schema from migrations, so tests also prove the migrations work."""
    assert TEST_DATABASE_URL
    env = {**os.environ, "DATABASE_URL": TEST_DATABASE_URL}
    for args in (["downgrade", "base"], ["upgrade", "head"]):
        result = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "alembic", *args], cwd=BACKEND_DIR, env=env, capture_output=True, text=True
        )
        assert result.returncode == 0, f"alembic {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}"
    return TEST_DATABASE_URL


@pytest_asyncio.fixture
async def engine(migrated_database: str) -> AsyncIterator[AsyncEngine]:
    eng = create_async_engine(migrated_database)
    async with eng.begin() as conn:
        # Seed tables (roles, permissions, role_permissions, subscription_plans) are kept.
        await conn.execute(
            text("TRUNCATE users, webhook_events, plan_prices, ai_usage_logs, system_settings CASCADE")
        )
        # The question bank has a created_by column that points at users, so the line above empties it too.
        # Put the seed content back, exactly as the migration writes it.
        await conn.run_sync(_reseed_question_bank)
    yield eng
    await eng.dispose()


class CapturingEmailSender:
    def __init__(self) -> None:
        self.sent: list = []

    async def send(self, message) -> None:  # noqa: ANN001
        self.sent.append(message)

    def token_from_last(self) -> str:
        match = re.search(r"token=([\w-]+)", self.sent[-1].text)
        assert match, f"no token in email: {self.sent[-1].text}"
        return match.group(1)


@pytest.fixture
def emails() -> CapturingEmailSender:
    return CapturingEmailSender()


@pytest.fixture
def test_settings(migrated_database: str):
    from app.core.config import Settings

    return Settings(
        app_env="test",
        database_url=migrated_database,
        secret_key=SecretStr("test-secret-key-that-is-long-enough-0123456789"),
        cors_origins=["http://localhost:5173"],
        log_level="WARNING",
        json_logs=False,
        google_client_id="test-client-id",
        google_client_secret=SecretStr("test-client-secret"),
        google_redirect_uri="http://localhost:5173/auth/google/callback",
        rl_login_ip=(1000, 60),
        rl_login_account=(6, 900),
        rl_register_ip=(1000, 60),
        rl_email_flow_ip=(1000, 60),
        rl_email_flow_account=(1000, 60),
        rl_api_user=(100000, 60),
        rl_account_actions=(1000, 60),
        rl_export_user=(1000, 60),
        rl_contact_ip=(1000, 60),
        support_email="support@example.com",
        deletion_grace_days=14,
    )


@pytest.fixture
def fake_llm():
    from tests.support.fakes import FakeLLM

    return FakeLLM()


@pytest.fixture
def fake_stt():
    from tests.support.fakes import FakeSTT

    return FakeSTT()


@pytest.fixture
def clock():
    from tests.support.fakes import FakeClock

    return FakeClock()


@pytest.fixture
def fake_tts():
    from tests.support.fakes import FakeTTS

    return FakeTTS()


@pytest.fixture
def storage(tmp_path):
    from app.storage.local import LocalStorage

    return LocalStorage(tmp_path / "recordings")


@pytest.fixture
def jobs():
    from app.tasks.jobs import InlineJobQueue

    return InlineJobQueue()


@pytest.fixture
def app_state(
    test_settings,
    engine: AsyncEngine,
    emails: CapturingEmailSender,
    fake_llm,
    fake_stt,
    fake_tts,
    storage,
    jobs,
    clock,
):
    """The mock test runs its report in this process (InlineJobQueue), against scripted providers."""
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.ai.gateway import AIGateway
    from app.api.deps import AppState
    from app.core.kv import InMemoryKeyValueStore
    from app.core.rate_limit import InMemoryRateLimiter
    from app.services.evaluation_service import EvaluationService
    from app.services.tutor_service import TutorReportService

    factory = async_sessionmaker(engine, expire_on_commit=False)
    gateway = AIGateway(session_factory=factory, llm=fake_llm)

    async def run_report(test_id) -> None:  # noqa: ANN001
        service = EvaluationService(factory, gateway=gateway, stt=fake_stt, storage=storage)
        await service.run(test_id, last_attempt=True)

    jobs.runner = run_report

    async def run_tutor_report(session_id) -> None:  # noqa: ANN001
        await TutorReportService(factory, gateway=gateway).run(session_id, last_attempt=True)

    jobs.tutor_runner = run_tutor_report
    return AppState(
        settings=test_settings,
        session_factory=factory,
        limiter=InMemoryRateLimiter(),
        kv=InMemoryKeyValueStore(),
        email=emails,
        http=httpx.AsyncClient(),
        gateway=gateway,
        stt=fake_stt,
        tts=fake_tts,
        storage=storage,
        jobs=jobs,
        clock=clock,
    )


@pytest_asyncio.fixture
async def client(test_settings, app_state) -> AsyncIterator[httpx.AsyncClient]:
    from app.main import create_app

    app = create_app(test_settings, app_state)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    await app_state.http.aclose()


@pytest_asyncio.fixture
async def make_client(test_settings, app_state):
    """Factory for extra clients with separate cookie jars (a second user or device)."""
    from app.main import create_app

    app = create_app(test_settings, app_state)
    opened: list[httpx.AsyncClient] = []

    def _make() -> httpx.AsyncClient:
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        opened.append(c)
        return c

    yield _make
    for c in opened:
        await c.aclose()


class StripeAPI:
    """A stand-in for api.stripe.com. Records what we send, and fails on demand."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.fail = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.fail:
            return httpx.Response(500, json={"error": {"message": "boom, internal detail"}})
        path = request.url.path
        if path == "/v1/checkout/sessions":
            return httpx.Response(200, json={"id": "cs_1", "url": "https://checkout.stripe.com/c/pay/cs_1"})
        if path == "/v1/billing_portal/sessions":
            return httpx.Response(200, json={"url": "https://billing.stripe.com/p/session/s_1"})
        return httpx.Response(200, json={"id": path.rsplit("/", 1)[-1]})

    def form(self, index: int = -1) -> dict[str, str]:
        from urllib.parse import parse_qs

        return {k: v[0] for k, v in parse_qs(self.requests[index].content.decode()).items()}


@pytest.fixture
def stripe_api() -> StripeAPI:
    return StripeAPI()


@pytest_asyncio.fixture
async def payments_on(test_settings, app_state, stripe_api: StripeAPI) -> AsyncIterator[StripeAPI]:
    """Card payments switched on, talking to the stand-in Stripe above. Without this fixture they are off."""
    from app.payments.stripe_provider import StripeProvider

    http = httpx.AsyncClient(transport=httpx.MockTransport(stripe_api.handler))
    test_settings.payments_enabled = True
    app_state.stripe = StripeProvider(
        secret_key="sk_test_not_real", webhook_secret="whsec_test_not_real", http=http
    )
    yield stripe_api
    await http.aclose()
