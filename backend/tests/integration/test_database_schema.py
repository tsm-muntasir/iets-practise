"""Schema-level guarantees, tested directly against PostgreSQL."""

import subprocess
import sys

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from tests.conftest import BACKEND_DIR, TEST_DATABASE_URL

pytestmark = pytest.mark.db


async def _user(conn, email="a@example.com"):
    return (
        await conn.execute(
            text(
                "INSERT INTO users (email, terms_accepted_at, terms_version, age_confirmed_at) "
                "VALUES (:e, now(), 'v', now()) RETURNING id"
            ),
            {"e": email},
        )
    ).scalar_one()


def test_models_and_migrations_have_no_drift(migrated_database):
    """`alembic check` fails if a model change was not accompanied by a migration."""
    import os

    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", "check"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


async def test_seeded_roles_permissions_and_plans(engine):
    async with engine.connect() as conn:
        roles = {r[0] for r in await conn.execute(text("SELECT name FROM roles"))}
        plans = {
            r[0]: r[1] for r in await conn.execute(text("SELECT code, entitlements FROM subscription_plans"))
        }
        admin_perms = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM role_permissions rp JOIN roles r ON r.id = rp.role_id WHERE r.name = 'admin'"
                )
            )
        ).scalar_one()
        learner_perms = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM role_permissions rp JOIN roles r ON r.id = rp.role_id WHERE r.name = 'learner'"
                )
            )
        ).scalar_one()
    assert {"learner", "admin", "content_manager", "support", "teacher"} <= roles
    assert set(plans) == {"free", "pro", "premium"}
    assert plans["free"]["speaking_minutes_per_day"] == 10 and plans["free"]["mock_tests_per_month"] == 1
    assert plans["pro"]["speaking_minutes_per_day"] == 45 and plans["pro"]["mock_tests_per_month"] == 8
    assert (
        plans["premium"]["speaking_minutes_per_day"] == 120 and plans["premium"]["mock_tests_per_month"] == 20
    )
    assert admin_perms >= 10 and learner_perms == 0  # learners hold no admin permission


def test_seeded_plan_entitlements_pass_application_validation(migrated_database):
    """The frozen migration copy must stay valid against the live schema in app.core.entitlements."""
    import asyncio

    from sqlalchemy.ext.asyncio import create_async_engine

    from app.core.entitlements import validate_entitlements

    async def read():
        eng = create_async_engine(migrated_database)
        async with eng.connect() as conn:
            rows = (await conn.execute(text("SELECT code, entitlements FROM subscription_plans"))).all()
        await eng.dispose()
        return rows

    for code, entitlements in asyncio.run(read()):
        assert validate_entitlements(entitlements) == [], code


async def test_email_is_unique_case_insensitively(engine):
    async with engine.begin() as conn:
        await _user(conn, "Ada@Example.com")
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await _user(conn, "ada@example.com")


async def test_deleting_a_user_cascades_owned_rows_but_keeps_audit_and_payments(engine):
    async with engine.begin() as conn:
        uid = await _user(conn)
        await conn.execute(
            text("INSERT INTO user_profiles (user_id, full_name) VALUES (:u, 'A')"), {"u": uid}
        )
        await conn.execute(text("INSERT INTO user_preferences (user_id) VALUES (:u)"), {"u": uid})
        await conn.execute(
            text(
                "INSERT INTO auth_sessions (user_id, family_id, token_hash, expires_at) "
                "VALUES (:u, gen_random_uuid(), 'h', now() + interval '1 day')"
            ),
            {"u": uid},
        )
        await conn.execute(
            text(
                "INSERT INTO usage_counters (user_id, feature_key, period_key, used) VALUES (:u,'f','d:1',5)"
            ),
            {"u": uid},
        )
        await conn.execute(
            text("INSERT INTO audit_logs (actor_user_id, action) VALUES (:u, 'x')"), {"u": uid}
        )
        await conn.execute(
            text(
                "INSERT INTO payments (user_id, provider, amount_minor, currency, status) VALUES (:u,'manual',100,'USD','succeeded')"
            ),
            {"u": uid},
        )
    async with engine.begin() as conn:
        await conn.execute(text("DELETE FROM users WHERE id = :u"), {"u": uid})
    async with engine.connect() as conn:
        for table in ("user_profiles", "user_preferences", "auth_sessions", "usage_counters"):
            assert (await conn.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one() == 0, table  # noqa: S608
        assert (await conn.execute(text("SELECT actor_user_id FROM audit_logs"))).scalar_one() is None
        assert (await conn.execute(text("SELECT user_id FROM payments"))).scalar_one() is None


@pytest.mark.parametrize(
    "sql",
    [
        "INSERT INTO user_profiles (user_id, full_name, target_band) VALUES (:u, 'A', 7.3)",
        "INSERT INTO user_profiles (user_id, full_name, target_band) VALUES (:u, 'A', 9.5)",
        "INSERT INTO user_profiles (user_id, full_name, daily_minutes) VALUES (:u, 'A', 20)",
        "INSERT INTO user_profiles (user_id, full_name, current_level) VALUES (:u, 'A', 'Z9')",
        "INSERT INTO user_preferences (user_id, accent) VALUES (:u, 'en-AU')",
        "INSERT INTO user_preferences (user_id, recording_retention_days) VALUES (:u, 366)",
    ],
)
async def test_check_constraints_reject_invalid_values(engine, sql):
    async with engine.begin() as conn:
        uid = await _user(conn)
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(text(sql), {"u": uid})


async def test_usage_counter_cannot_go_negative_and_is_unique_per_period(engine):
    async with engine.begin() as conn:
        uid = await _user(conn)
        await conn.execute(
            text("INSERT INTO usage_counters (user_id, feature_key, period_key) VALUES (:u,'f','d:1')"),
            {"u": uid},
        )
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(text("UPDATE usage_counters SET used = -1"))
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                text("INSERT INTO usage_counters (user_id, feature_key, period_key) VALUES (:u,'f','d:1')"),
                {"u": uid},
            )


async def test_only_one_live_subscription_per_user(engine):
    async with engine.begin() as conn:
        uid = await _user(conn)
        plan = (await conn.execute(text("SELECT id FROM subscription_plans WHERE code='pro'"))).scalar_one()
        insert = text(
            "INSERT INTO subscriptions (user_id, plan_id, status, provider) VALUES (:u, :p, :s, 'manual')"
        )
        await conn.execute(insert, {"u": uid, "p": plan, "s": "active"})
        await conn.execute(insert, {"u": uid, "p": plan, "s": "expired"})  # history is fine
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(insert, {"u": uid, "p": plan, "s": "past_due"})


async def test_plan_price_shape_is_enforced(engine):
    async with engine.begin() as conn:
        plan = (await conn.execute(text("SELECT id FROM subscription_plans WHERE code='pro'"))).scalar_one()
    bad = [
        "INSERT INTO plan_prices (plan_id, provider, kind, currency, amount_minor) VALUES (:p,'stripe','recurring','USD',799)",
        "INSERT INTO plan_prices (plan_id, provider, kind, interval, duration_days, currency, amount_minor) "
        "VALUES (:p,'stripe','recurring','month',30,'USD',799)",
        "INSERT INTO plan_prices (plan_id, provider, kind, currency, amount_minor) VALUES (:p,'manual','prepaid_pass','BDT',100)",
    ]
    for sql in bad:
        with pytest.raises(IntegrityError):
            async with engine.begin() as conn:
                await conn.execute(text(sql), {"p": plan})
    good = text(
        "INSERT INTO plan_prices (plan_id, provider, kind, interval, currency, amount_minor) "
        "VALUES (:p,'stripe','recurring','month','USD',799)"
    )
    async with engine.begin() as conn:
        await conn.execute(good, {"p": plan})
    with pytest.raises(IntegrityError):  # same offer twice
        async with engine.begin() as conn:
            await conn.execute(good, {"p": plan})


async def test_webhook_event_ids_are_unique_per_provider(engine):
    insert = text(
        "INSERT INTO webhook_events (provider, event_id, event_type, payload) VALUES ('stripe','evt_1','x','{}')"
    )
    async with engine.begin() as conn:
        await conn.execute(insert)
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(insert)


async def test_a_learner_has_one_open_manual_payment_and_a_transaction_id_is_used_once(engine):
    insert = text(
        "INSERT INTO payments (user_id, provider, amount_minor, currency, status, provider_payment_id) "
        "VALUES (:u, :pv, 100, 'BDT', :s, :t)"
    )
    async with engine.begin() as conn:
        a, b = await _user(conn, "a@example.com"), await _user(conn, "b@example.com")
        await conn.execute(
            insert, {"u": a, "pv": "manual", "s": "rejected", "t": None}
        )  # closed ones are history
        await conn.execute(insert, {"u": a, "pv": "manual", "s": "rejected", "t": None})
        await conn.execute(insert, {"u": a, "pv": "manual", "s": "pending", "t": None})
        await conn.execute(
            insert, {"u": a, "pv": "stripe", "s": "pending", "t": None}
        )  # the rule is for manual only
    with pytest.raises(IntegrityError):  # a second open one for the same learner, even once submitted
        async with engine.begin() as conn:
            await conn.execute(insert, {"u": a, "pv": "manual", "s": "pending_review", "t": "TXN-1"})
    async with engine.begin() as conn:
        await conn.execute(insert, {"u": b, "pv": "manual", "s": "pending_review", "t": "TXN-2"})
    with pytest.raises(IntegrityError):  # the same transaction id for another learner
        async with engine.begin() as conn:
            await conn.execute(insert, {"u": a, "pv": "manual", "s": "rejected", "t": "TXN-2"})
