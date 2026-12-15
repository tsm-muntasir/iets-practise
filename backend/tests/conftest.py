"""Shared fixtures.

Integration tests need a real PostgreSQL (`TEST_DATABASE_URL`, asyncpg driver). They are
skipped when it is not set, and CI always sets it. SQLite is deliberately not used: the schema
relies on citext, JSONB, partial indexes and check constraints.
"""

import os
import re
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

BACKEND_DIR = Path(__file__).resolve().parent.parent
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if TEST_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL is not set (PostgreSQL required)")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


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
        await conn.execute(text("TRUNCATE users, webhook_events, plan_prices CASCADE"))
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
    )


@pytest.fixture
def app_state(test_settings, engine: AsyncEngine, emails: CapturingEmailSender):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.api.deps import AppState
    from app.core.kv import InMemoryKeyValueStore
    from app.core.rate_limit import InMemoryRateLimiter

    return AppState(
        settings=test_settings,
        session_factory=async_sessionmaker(engine, expire_on_commit=False),
        limiter=InMemoryRateLimiter(),
        kv=InMemoryKeyValueStore(),
        email=emails,
        http=httpx.AsyncClient(),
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
