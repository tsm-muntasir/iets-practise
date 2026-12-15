"""Test configuration shared by every test. Deliberately imports no third-party package except
pytest, so `pytest tests/unit` runs with nothing installed beyond pytest itself.

Integration fixtures (database, HTTP client) live in tests/integration/conftest.py.

Integration tests need a real PostgreSQL (`TEST_DATABASE_URL`, asyncpg driver). They are skipped
when it is not set, and CI always sets it. SQLite is deliberately not used: the schema relies on
citext, JSONB, partial indexes and check constraints.
"""

import os
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if TEST_DATABASE_URL:
        return
    skip = pytest.mark.skip(reason="TEST_DATABASE_URL is not set (PostgreSQL required)")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)
