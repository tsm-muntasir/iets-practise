from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.services.account_service import purge_due_deletions, purge_expired_auth_rows
from tests.integration.helpers import (
    API,
    CSRF,
    GOOD_PASSWORD,
    bearer,
    login,
    signed_in,
)

pytestmark = pytest.mark.db

NEW_PASSWORD = "a brand new passphrase 42"


# ---- change password ---------------------------------------------------------------------------
async def test_change_password_ends_other_sessions_but_keeps_this_one(client, make_client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    other_device = make_client()
    assert (await login(other_device, "ada@example.com")).status_code == 200

    response = await client.post(
        f"{API}/auth/change-password",
        headers=bearer(access),
        json={"current_password": GOOD_PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert response.status_code == 200 and "1 other device" in response.json()["message"]
    assert (await client.post(f"{API}/auth/refresh", headers=CSRF)).status_code == 200  # this device stays in
    assert (await other_device.post(f"{API}/auth/refresh", headers=CSRF)).status_code == 401
    assert (await login(make_client(), "ada@example.com", GOOD_PASSWORD)).status_code == 401
    assert (await login(make_client(), "ada@example.com", NEW_PASSWORD)).status_code == 200
    assert "password was changed" in emails.sent[-1].subject


async def test_change_password_needs_the_right_current_password_and_a_strong_new_one(client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    url = f"{API}/auth/change-password"
    wrong = await client.post(
        url, headers=bearer(access), json={"current_password": "nope-nope-nope", "new_password": NEW_PASSWORD}
    )
    assert wrong.status_code == 401 and wrong.json()["error"]["code"] == "invalid_password"
    weak = await client.post(
        url, headers=bearer(access), json={"current_password": GOOD_PASSWORD, "new_password": "short"}
    )
    assert weak.status_code == 422 and weak.json()["error"]["code"] == "weak_password"
    same = await client.post(
        url, headers=bearer(access), json={"current_password": GOOD_PASSWORD, "new_password": GOOD_PASSWORD}
    )
    assert same.status_code == 422
    assert (await login(client, "ada@example.com", GOOD_PASSWORD)).status_code == 200  # nothing changed


async def test_change_password_requires_login(client):
    response = await client.post(
        f"{API}/auth/change-password", json={"current_password": "x", "new_password": "y"}
    )
    assert response.status_code == 401


async def test_change_password_is_rate_limited(client, emails, app_state, test_settings):
    app_state.settings = test_settings.model_copy(update={"rl_account_actions": (2, 60)})
    access = await signed_in(client, emails, "ada@example.com")
    body = {"current_password": "wrong-wrong-wrong", "new_password": NEW_PASSWORD}
    for _ in range(2):
        assert (
            await client.post(f"{API}/auth/change-password", headers=bearer(access), json=body)
        ).status_code == 401
    assert (
        await client.post(f"{API}/auth/change-password", headers=bearer(access), json=body)
    ).status_code == 429


# ---- deletion ----------------------------------------------------------------------------------
async def test_deletion_request_needs_confirmation_and_password(client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    url = f"{API}/users/me/delete-request"
    assert (
        await client.post(url, headers=bearer(access), json={"password": GOOD_PASSWORD, "confirm": False})
    ).status_code == 422
    wrong = await client.post(
        url, headers=bearer(access), json={"password": "nope-nope-nope", "confirm": True}
    )
    assert wrong.status_code == 401 and wrong.json()["error"]["code"] == "invalid_password"
    assert (await client.get(f"{API}/users/me", headers=bearer(access))).status_code == 200  # still active


async def test_deletion_schedules_ends_sessions_and_blocks_login(client, emails, engine):
    access = await signed_in(client, emails, "ada@example.com")
    response = await client.post(
        f"{API}/users/me/delete-request",
        headers=bearer(access),
        json={"password": GOOD_PASSWORD, "confirm": True},
    )
    assert response.status_code == 200 and response.json()["grace_days"] == 14
    when = datetime.fromisoformat(response.json()["scheduled_for"])
    assert timedelta(days=13) < when - datetime.now(UTC) <= timedelta(days=14)

    assert (
        await client.get(f"{API}/users/me", headers=bearer(access))
    ).status_code == 403  # same token, now refused
    assert (await client.post(f"{API}/auth/refresh", headers=CSRF)).status_code == 401
    blocked = await login(client, "ada@example.com")
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "account_pending_deletion"
    assert "scheduled for deletion" in emails.sent[-1].subject
    async with engine.connect() as conn:
        assert (await conn.execute(text("SELECT status FROM users"))).scalar_one() == "pending_deletion"


async def test_cancel_link_restores_the_account_once(client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    await client.post(
        f"{API}/users/me/delete-request",
        headers=bearer(access),
        json={"password": GOOD_PASSWORD, "confirm": True},
    )
    token = emails.token_from_last()
    assert (await client.post(f"{API}/auth/cancel-deletion", json={"token": token})).status_code == 200
    assert (await login(client, "ada@example.com")).status_code == 200
    again = await client.post(f"{API}/auth/cancel-deletion", json={"token": token})
    assert again.status_code == 400 and again.json()["error"]["code"] == "invalid_token"


async def test_purge_deletes_only_accounts_past_their_grace_period_and_keeps_financial_and_audit_rows(
    client, emails, engine, app_state
):
    access = await signed_in(client, emails, "ada@example.com")
    await signed_in(client, emails, "bob@example.com")
    await client.post(
        f"{API}/users/me/delete-request",
        headers=bearer(access),
        json={"password": GOOD_PASSWORD, "confirm": True},
    )
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO payments (user_id, provider, amount_minor, currency, status) "
                "SELECT id, 'manual', 100, 'USD', 'succeeded' FROM users WHERE email = 'ada@example.com'"
            )
        )
    async with app_state.session_factory() as db:
        assert await purge_due_deletions(db, datetime.now(UTC)) == 0  # not due yet
    async with app_state.session_factory() as db:
        assert await purge_due_deletions(db, datetime.now(UTC) + timedelta(days=15)) == 1

    async with engine.connect() as conn:
        emails_left = {r[0] for r in await conn.execute(text("SELECT email FROM users"))}
        assert emails_left == {"bob@example.com"}
        for table in ("user_profiles", "user_preferences", "auth_sessions", "auth_tokens", "user_roles"):
            owners = (await conn.execute(text(f"SELECT count(DISTINCT user_id) FROM {table}"))).scalar_one()
            assert owners <= 1, table  # only Bob's rows remain
        assert (await conn.execute(text("SELECT user_id FROM payments"))).scalar_one() is None
        assert (
            await conn.execute(text("SELECT count(*) FROM audit_logs WHERE action = 'account.deleted'"))
        ).scalar_one() == 1
        # Her audit history survives, now with no reference to a user.
        orphaned = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM audit_logs WHERE action = 'auth.register' AND actor_user_id IS NULL"
                )
            )
        ).scalar_one()
        assert orphaned == 1


async def test_purge_housekeeping_drops_only_long_expired_rows(client, emails, engine, app_state):
    await signed_in(client, emails, "ada@example.com")
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE auth_tokens SET expires_at = now() - interval '40 days'"))
        await conn.execute(
            text(
                "INSERT INTO auth_sessions (user_id, family_id, token_hash, expires_at) "
                "SELECT id, gen_random_uuid(), 'old-hash', now() - interval '40 days' FROM users"
            )
        )
    async with app_state.session_factory() as db:
        result = await purge_expired_auth_rows(db, datetime.now(UTC))
    assert result["sessions"] == 1 and result["tokens"] >= 1
    async with engine.connect() as conn:
        assert (
            await conn.execute(text("SELECT count(*) FROM auth_sessions"))
        ).scalar_one() == 1  # the live login stays


# ---- export ------------------------------------------------------------------------------------
async def test_export_contains_the_users_own_data_and_no_secrets(client, make_client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    other = make_client()
    await signed_in(other, emails, "bob@example.com")
    response = await client.post(f"{API}/users/me/export", headers=bearer(access))
    assert response.status_code == 200
    assert (
        "attachment" in response.headers["content-disposition"]
        and response.headers["cache-control"] == "no-store"
    )
    data = response.json()
    assert data["account"]["email"] == "ada@example.com" and data["account"]["has_password"] is True
    assert data["profile"]["full_name"] == "Test Learner" and data["export_format_version"] == 1
    assert data["login_sessions"] and "token" not in str(data["login_sessions"]).lower()
    body = response.text
    for secret in ("password_hash", "$argon2", "bob@example.com"):
        assert secret not in body
    assert any(a["action"] == "auth.login" for a in data["activity_log"])


async def test_export_requires_login(client):
    assert (await client.post(f"{API}/users/me/export")).status_code == 401


# ---- plan --------------------------------------------------------------------------------------
async def test_new_user_is_on_free_with_the_approved_limits(client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    plan = (await client.get(f"{API}/users/me/plan", headers=bearer(access))).json()
    assert plan["plan_code"] == "free" and plan["source"] == "plan"
    assert (
        plan["entitlements"]["speaking_minutes_per_day"] == 10
        and plan["entitlements"]["mock_tests_per_month"] == 1
    )


async def test_override_and_live_subscription_change_the_resolved_plan(client, emails, engine):
    access = await signed_in(client, emails, "ada@example.com")
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO user_entitlement_overrides (user_id, entitlements, reason) "
                "SELECT id, '{\"speaking_minutes_per_day\": 20}'::jsonb, 'goodwill' FROM users"
            )
        )
    plan = (await client.get(f"{API}/users/me/plan", headers=bearer(access))).json()
    assert plan["source"] == "plan+override" and plan["entitlements"]["speaking_minutes_per_day"] == 20
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO subscriptions (user_id, plan_id, status, provider, current_period_end) "
                "SELECT u.id, p.id, 'active', 'manual', now() + interval '10 days' FROM users u, subscription_plans p WHERE p.code = 'pro'"
            )
        )
    plan = (await client.get(f"{API}/users/me/plan", headers=bearer(access))).json()
    assert plan["plan_code"] == "pro" and plan["entitlements"]["mock_tests_per_month"] == 8


async def test_expired_subscription_falls_back_to_free(client, emails, engine):
    access = await signed_in(client, emails, "ada@example.com")
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO subscriptions (user_id, plan_id, status, provider, current_period_end) "
                "SELECT u.id, p.id, 'active', 'manual', now() - interval '1 day' FROM users u, subscription_plans p WHERE p.code = 'premium'"
            )
        )
    assert (await client.get(f"{API}/users/me/plan", headers=bearer(access))).json()["plan_code"] == "free"
