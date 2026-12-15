import pytest
from sqlalchemy import text

from app.core.provider_errors import (
    AIOutputInvalid,
    ProviderAuthError,
    ProviderNotConfigured,
    ProviderQuotaExhausted,
    ProviderTimeout,
)
from tests.integration.helpers import API, bearer, grant_role, signed_in

pytestmark = pytest.mark.db

REPLY = '{"status": "ok", "echo": "ping"}'
PRICE = {
    "provider": "openai",
    "model": "m-1",
    "input_per_million_usd": "2.5",
    "output_per_million_usd": "10",
    "effective_from": "2026-12-01",
}


async def admin_token(client, emails, engine, email="admin@example.com") -> str:
    token = await signed_in(client, emails, email)
    await grant_role(engine, email, "admin")
    return token


# ---- allowances --------------------------------------------------------------------------------
async def test_allowances_show_the_approved_free_limits_and_when_they_reset(client, emails):
    token = await signed_in(client, emails, "ada@example.com")
    response = await client.get(f"{API}/usage/allowances", headers=bearer(token))
    assert response.status_code == 200
    by_feature = {a["feature"]: a for a in response.json()["allowances"]}
    assert set(by_feature) == {"speaking_seconds", "mock_tests", "ai_text_requests"}
    speaking = by_feature["speaking_seconds"]
    assert (speaking["limit"], speaking["used"], speaking["remaining"], speaking["unit"]) == (
        600,
        0,
        600,
        "seconds",
    )  # 10 minutes
    assert by_feature["mock_tests"]["limit"] == 1 and by_feature["mock_tests"]["unit"] == "count"
    assert speaking["resets_at"].endswith("Z") and speaking["warning"] is None  # UTC midnight


async def test_allowances_reflect_use_and_warn_near_the_limit(client, emails, engine):
    token = await signed_in(client, emails, "ada@example.com")
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO usage_counters (user_id, feature_key, period_key, used) "
                "SELECT id, 'ai_text_requests', 'd:' || to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD'), 25 FROM users"
            )
        )
    items = {
        a["feature"]: a
        for a in (await client.get(f"{API}/usage/allowances", headers=bearer(token))).json()["allowances"]
    }
    assert (
        items["ai_text_requests"]["used"],
        items["ai_text_requests"]["remaining"],
        items["ai_text_requests"]["warning"],
    ) == (25, 5, "near_limit")


async def test_allowances_require_login_and_show_only_your_own_usage(client, make_client, emails, engine):
    assert (await client.get(f"{API}/usage/allowances")).status_code == 401
    a = await signed_in(client, emails, "ada@example.com")
    other = make_client()
    b = await signed_in(other, emails, "bob@example.com")
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO usage_counters (user_id, feature_key, period_key, used) "
                "SELECT id, 'ai_text_requests', 'd:' || to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD'), 9 FROM users WHERE email = 'ada@example.com'"
            )
        )
    mine = {
        x["feature"]: x
        for x in (await client.get(f"{API}/usage/allowances", headers=bearer(a))).json()["allowances"]
    }
    theirs = {
        x["feature"]: x
        for x in (await other.get(f"{API}/usage/allowances", headers=bearer(b))).json()["allowances"]
    }
    assert mine["ai_text_requests"]["used"] == 9 and theirs["ai_text_requests"]["used"] == 0


async def test_an_admin_changing_a_plan_limit_takes_effect_on_the_next_request_with_no_code_change(
    client, emails, engine
):
    token = await signed_in(client, emails, "ada@example.com")
    set_limit = "UPDATE subscription_plans SET entitlements = jsonb_set(entitlements, '{speaking_minutes_per_day}', CAST(:v AS jsonb)) WHERE code = 'free'"
    async with engine.begin() as conn:
        await conn.execute(text(set_limit), {"v": "25"})
    try:
        items = (await client.get(f"{API}/usage/allowances", headers=bearer(token))).json()["allowances"]
        assert next(a for a in items if a["feature"] == "speaking_seconds")["limit"] == 25 * 60
    finally:  # seeded plans are shared by every test, so put the approved value back
        async with engine.begin() as conn:
            await conn.execute(text(set_limit), {"v": "10"})


async def test_a_global_cap_beats_a_generous_plan(client, emails, engine):
    token = await signed_in(client, emails, "ada@example.com")
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO system_settings (key, value) VALUES ('entitlement_caps', '{\"speaking_minutes_per_day\": 4}')"
            )
        )
    speaking = next(
        a
        for a in (await client.get(f"{API}/usage/allowances", headers=bearer(token))).json()["allowances"]
        if a["feature"] == "speaking_seconds"
    )
    assert speaking["limit"] == 4 * 60


# ---- admin provider test -----------------------------------------------------------------------
async def test_admin_provider_test_makes_one_real_call_through_the_gateway_and_charges_nobody(
    client, emails, engine, fake_llm
):
    token = await admin_token(client, emails, engine)
    fake_llm.script(REPLY)
    response = await client.post(f"{API}/admin/system/providers/llm/test", headers=bearer(token))
    body = response.json()
    assert response.status_code == 200 and body["ok"] is True
    assert (
        body["provider"],
        body["model"],
        body["input_tokens"],
        body["output_tokens"],
        body["attempts"],
    ) == ("fake", "fake-model", 10, 5, 1)
    async with engine.connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM usage_counters"))).scalar_one() == 0
        assert (
            await conn.execute(text("SELECT feature FROM ai_usage_logs"))
        ).scalar_one() == "admin.provider_test"
        assert (
            await conn.execute(
                text("SELECT count(*) FROM audit_logs WHERE action = 'admin.ai_provider_tested'")
            )
        ).scalar_one() == 1


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (ProviderAuthError("sk-LEAK"), "provider_auth_error"),
        (ProviderQuotaExhausted("sk-LEAK"), "provider_quota_exhausted"),
        (ProviderTimeout("sk-LEAK"), "provider_timeout"),
        (ProviderNotConfigured("sk-LEAK"), "provider_not_configured"),
        (AIOutputInvalid("sk-LEAK"), "ai_output_invalid"),
    ],
)
async def test_admin_provider_test_explains_failures_without_leaking_vendor_text(
    client, emails, engine, fake_llm, error, code
):
    token = await admin_token(client, emails, engine)
    fake_llm.script(error)
    response = await client.post(f"{API}/admin/system/providers/llm/test", headers=bearer(token))
    body = response.json()
    assert response.status_code == 200 and body["ok"] is False and body["error_code"] == code
    assert body["message"] and "LEAK" not in response.text


async def test_the_provider_test_is_admin_only(client, emails):
    token = await signed_in(client, emails, "ada@example.com")
    assert (await client.post(f"{API}/admin/system/providers/llm/test")).status_code == 401
    assert (
        await client.post(f"{API}/admin/system/providers/llm/test", headers=bearer(token))
    ).status_code == 403


# ---- error mapping for features ----------------------------------------------------------------
async def test_a_provider_failure_inside_a_request_becomes_a_safe_api_error(
    emails, client, app_state, fake_llm
):
    import httpx

    from app.ai.library import CONNECTIVITY_CHECK
    from app.main import create_app

    token = await signed_in(client, emails, "ada@example.com")
    fake_llm.script(ProviderAuthError("sk-LEAK vendor detail"))

    async def boom():
        await app_state.gateway.run(CONNECTIVITY_CHECK, {"word": "ping"}, feature="test.boom")

    app = create_app(app_state.settings, app_state)
    app.add_api_route(f"{API}/_boom", boom)  # added to this test's app only
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        response = await c.get(f"{API}/_boom", headers=bearer(token))
    assert response.status_code == 503 and response.json()["error"]["code"] == "ai_unavailable"
    assert "LEAK" not in response.text and "vendor" not in response.text


# ---- usage report ------------------------------------------------------------------------------
async def test_usage_report_totals_group_and_treat_unknown_cost_as_unknown(client, emails, engine):
    token = await admin_token(client, emails, engine)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO ai_usage_logs (feature, provider, model, status, input_tokens, output_tokens, cost_micro_usd, is_dev_fallback) VALUES "
                "('tutor.turn', 'openai', 'm-1', 'ok', 100, 50, 900, false),"
                "('tutor.turn', 'openai', 'm-1', 'ok', 100, 50, NULL, false),"
                "('ielts.evaluate', 'openai', 'm-1', 'timeout', 0, 0, NULL, false),"
                "('admin.provider_test', 'dev-fallback', 'dev-fallback', 'ok', 0, 0, NULL, true)"
            )
        )
    body = (await client.get(f"{API}/admin/ai-usage?days=7", headers=bearer(token))).json()
    t = body["totals"]
    assert (
        t["calls"],
        t["ok"],
        t["input_tokens"],
        t["output_tokens"],
        t["cost_micro_usd"],
        t["dev_fallback_calls"],
    ) == (4, 3, 200, 100, 900, 1)
    assert t["calls_with_unknown_cost"] == 2 and body["failure_rate"] == 0.25
    assert {r["status"]: r["calls"] for r in body["by_status"]} == {"ok": 3, "timeout": 1}
    assert {r["feature"]: r["calls"] for r in body["by_feature"]} == {
        "tutor.turn": 2,
        "ielts.evaluate": 1,
        "admin.provider_test": 1,
    }
    assert "unknown, not zero" in body["cost_note"] and len(body["by_day"]) == 1


async def test_usage_report_window_and_validation(client, emails, engine):
    token = await admin_token(client, emails, engine)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO ai_usage_logs (feature, provider, status, created_at) VALUES ('old', 'p', 'ok', now() - interval '40 days')"
            )
        )
    assert (await client.get(f"{API}/admin/ai-usage?days=30", headers=bearer(token))).json()["totals"][
        "calls"
    ] == 0
    assert (await client.get(f"{API}/admin/ai-usage?days=60", headers=bearer(token))).json()["totals"][
        "calls"
    ] == 1
    assert (await client.get(f"{API}/admin/ai-usage?days=0", headers=bearer(token))).status_code == 422
    assert (await client.get(f"{API}/admin/ai-usage?days=9999", headers=bearer(token))).status_code == 422
    empty = (await client.get(f"{API}/admin/ai-usage?days=1", headers=bearer(token))).json()
    assert empty["failure_rate"] is None  # no calls, so no rate


# ---- pricing -----------------------------------------------------------------------------------
async def test_pricing_starts_empty_with_a_warning_and_can_be_set_and_audited(client, emails, engine):
    token = await admin_token(client, emails, engine)
    initial = (await client.get(f"{API}/admin/system/ai-pricing", headers=bearer(token))).json()
    assert initial["configured"] is False and "unknown" in initial["warning"]
    saved = await client.put(
        f"{API}/admin/system/ai-pricing", headers=bearer(token), json={"entries": [PRICE]}
    )
    assert saved.status_code == 200 and saved.json()["configured"] is True and saved.json()["warning"] is None
    assert (await client.get(f"{API}/admin/system/ai-pricing", headers=bearer(token))).json()["entries"][0][
        "input_per_million_usd"
    ] == "2.5"
    async with engine.connect() as conn:
        meta = (
            await conn.execute(
                text("SELECT metadata FROM audit_logs WHERE action = 'admin.ai_pricing_updated'")
            )
        ).scalar_one()
    assert meta == {"entries_before": 0, "entries_after": 1}


@pytest.mark.parametrize(
    "bad",
    [
        {**PRICE, "input_per_million_usd": "-1"},
        {**PRICE, "output_per_million_usd": "abc"},
        {**PRICE, "effective_from": "2026-13-45"},
        {**PRICE, "provider": ""},
    ],
)
async def test_invalid_prices_are_rejected_and_nothing_is_stored(client, emails, engine, bad):
    token = await admin_token(client, emails, engine)
    response = await client.put(
        f"{API}/admin/system/ai-pricing", headers=bearer(token), json={"entries": [bad]}
    )
    assert response.status_code == 422
    assert (await client.get(f"{API}/admin/system/ai-pricing", headers=bearer(token))).json()[
        "configured"
    ] is False


async def test_pricing_endpoints_are_admin_only_and_reading_needs_only_read_permission(
    client, emails, engine
):
    token = await signed_in(client, emails, "ada@example.com")
    assert (await client.get(f"{API}/admin/system/ai-pricing", headers=bearer(token))).status_code == 403
    assert (
        await client.put(f"{API}/admin/system/ai-pricing", headers=bearer(token), json={"entries": []})
    ).status_code == 403
    assert (await client.get(f"{API}/admin/ai-usage", headers=bearer(token))).status_code == 403


async def test_a_stored_price_is_used_for_later_calls_and_an_invalid_stored_table_means_unknown_cost(
    client, emails, engine, app_state, fake_llm
):
    from app.ai.library import CONNECTIVITY_CHECK

    token = await admin_token(client, emails, engine)
    await client.put(
        f"{API}/admin/system/ai-pricing",
        headers=bearer(token),
        json={"entries": [{**PRICE, "provider": "fake", "model": "fake-model"}]},
    )
    fake_llm.script(REPLY)
    await app_state.gateway.run(CONNECTIVITY_CHECK, {"word": "ping"}, feature="t")
    async with engine.begin() as conn:
        cost = (
            await conn.execute(text("SELECT cost_micro_usd FROM ai_usage_logs WHERE feature = 't'"))
        ).scalar_one()
        await conn.execute(
            text(
                'UPDATE system_settings SET value = \'{"entries": [{"provider": "x"}]}\'::jsonb WHERE key = \'ai_pricing\''
            )
        )
    assert cost == round(10 * 2.5 + 5 * 10)
    fake_llm.script(REPLY)
    await app_state.gateway.run(CONNECTIVITY_CHECK, {"word": "ping"}, feature="t2")
    async with engine.connect() as conn:
        assert (
            await conn.execute(text("SELECT cost_micro_usd FROM ai_usage_logs WHERE feature = 't2'"))
        ).scalar_one() is None


# ---- configuration -----------------------------------------------------------------------------
def test_dev_fallback_is_refused_as_the_llm_fallback_provider_in_production():
    from pydantic import SecretStr

    from app.core.config import Settings

    with pytest.raises(ValueError, match="dev-fallback"):
        Settings(
            app_env="production",
            secret_key=SecretStr("x" * 40),
            cookie_secure=True,
            email_backend="smtp",
            smtp_host="h",
            frontend_url="https://a.example.com",
            cors_origins=["https://a.example.com"],
            llm_fallback_provider="dev-fallback",
        )


def test_factory_builds_nothing_when_unconfigured_and_wraps_a_real_provider_when_configured():
    import httpx
    from pydantic import SecretStr

    from app.ai.factory import build_llm, llm_status
    from app.core.config import Settings

    base = dict(app_env="test", secret_key=SecretStr("x" * 40))
    assert build_llm(Settings(**base), httpx.AsyncClient()) is None
    half = Settings(**base, llm_provider="openai", openai_api_key=SecretStr("k"))
    assert build_llm(half, httpx.AsyncClient()) is None and llm_status(half).missing == (
        "OPENAI_MODEL_FAST",
        "OPENAI_MODEL_QUALITY",
    )
    full = Settings(
        **base,
        llm_provider="openai",
        openai_api_key=SecretStr("k"),
        openai_model_fast="a",
        openai_model_quality="b",
    )
    assert build_llm(full, httpx.AsyncClient()).name == "openai"
    with_fallback = Settings(
        **base,
        llm_provider="openai",
        openai_api_key=SecretStr("k"),
        openai_model_fast="a",
        openai_model_quality="b",
        llm_fallback_provider="dev-fallback",
    )
    assert (
        build_llm(with_fallback, httpx.AsyncClient()).name == "openai"
    )  # the fallback only steps in on failure
