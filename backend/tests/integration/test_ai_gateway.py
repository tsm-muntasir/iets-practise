import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy import text

from app.ai.gateway import AIGateway
from app.ai.library import CONNECTIVITY_CHECK
from app.core.provider_errors import (
    AIOutputInvalid,
    ProviderNotConfigured,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.core.quota import Feature
from app.services.quota_service import QuotaExceeded, QuotaService
from tests.integration.helpers import signed_in, user_id

pytestmark = pytest.mark.db

REPLY = '{"status": "ok", "echo": "ping"}'


async def usage_rows(engine):
    async with engine.connect() as conn:
        return (await conn.execute(text("SELECT * FROM ai_usage_logs ORDER BY id"))).mappings().all()


async def counter(engine, feature="ai_text_requests") -> int:
    async with engine.connect() as conn:
        return int(
            (
                await conn.execute(
                    text("SELECT coalesce(sum(used), 0) FROM usage_counters WHERE feature_key = :f"),
                    {"f": feature},
                )
            ).scalar_one()
        )


async def make_user(client, emails, engine, email="ada@example.com"):
    await signed_in(client, emails, email)
    return await user_id(engine, email)


async def set_override(engine, uid, json_text: str):
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO user_entitlement_overrides (user_id, entitlements, reason) VALUES (:u, CAST(:j AS jsonb), 'test')"
            ),
            {"u": uid, "j": json_text},
        )


async def run(app_state, uid=None, charge=Feature.AI_TEXT_REQUESTS, source_id=None):
    return await app_state.gateway.run(
        CONNECTIVITY_CHECK,
        {"word": "ping"},
        feature="test.feature",
        user_id=uid,
        charge=charge if uid else None,
        source_id=source_id,
    )


# ---- logging -----------------------------------------------------------------------------------
async def test_success_is_logged_with_tokens_provenance_and_unknown_cost(
    client, emails, engine, app_state, fake_llm
):
    fake_llm.script(REPLY)
    uid = await make_user(client, emails, engine)
    result = await run(app_state, uid)
    assert result.value.echo == "ping"
    (row,) = await usage_rows(engine)
    assert (row["status"], row["provider"], row["model"], row["feature"]) == (
        "ok",
        "fake",
        "fake-model",
        "test.feature",
    )
    assert (row["prompt_id"], row["prompt_version"], row["attempts"]) == ("system.connectivity_check", 1, 1)
    assert (row["input_tokens"], row["output_tokens"], row["user_id"]) == (10, 5, uid)
    assert row["cost_micro_usd"] is None  # no price configured: unknown, never zero
    assert row["is_dev_fallback"] is False


async def test_cost_is_computed_when_a_price_exists_for_that_provider_and_model(
    client, emails, engine, app_state, fake_llm
):
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO system_settings (key, value) VALUES ('ai_pricing', CAST(:v AS jsonb))"),
            {
                "v": '{"entries": [{"provider": "fake", "model": "fake-model", "input_per_million_usd": "2", "output_per_million_usd": "8", "effective_from": "2020-01-01"}]}'
            },
        )
    fake_llm.script(REPLY)
    await run(app_state, None)
    (row,) = await usage_rows(engine)
    assert row["cost_micro_usd"] == 10 * 2 + 5 * 8  # tokens times USD per million is micro-USD


async def test_a_repaired_reply_logs_both_attempts_tokens(client, emails, engine, app_state, fake_llm):
    fake_llm.script('{"status": "nope", "echo": "x"}', REPLY)
    await run(app_state, None)
    (row,) = await usage_rows(engine)
    assert row["attempts"] == 2 and row["input_tokens"] == 20 and row["output_tokens"] == 10


async def test_failures_are_logged_too_with_a_status_and_no_vendor_text(
    client, emails, engine, app_state, fake_llm
):
    fake_llm.script(ProviderTimeout("vendor said SECRET"), AIOutputInvalid("bad"))
    for _ in range(2):
        with pytest.raises((ProviderTimeout, AIOutputInvalid)):
            await run(app_state, None)
    rows = await usage_rows(engine)
    assert [(r["status"], r["error_code"]) for r in rows] == [
        ("timeout", "provider_timeout"),
        ("invalid_output", "ai_output_invalid"),
    ]
    assert "SECRET" not in str(rows)


async def test_an_unconfigured_provider_is_reported_and_logged_not_faked(client, emails, engine, app_state):
    gateway = AIGateway(session_factory=app_state.session_factory, llm=None)
    with pytest.raises(ProviderNotConfigured):
        await gateway.run(CONNECTIVITY_CHECK, {"word": "ping"}, feature="test.feature")
    (row,) = await usage_rows(engine)
    assert row["status"] == "not_configured" and row["provider"] == "none"


async def test_dev_fallback_output_is_flagged_in_the_log(client, emails, engine, app_state):
    from app.ai.providers.dev_fallback import DevFallbackLLM

    gateway = AIGateway(session_factory=app_state.session_factory, llm=DevFallbackLLM())
    result = await gateway.run(CONNECTIVITY_CHECK, {"word": "ping"}, feature="test.feature")
    assert result.is_dev_fallback is True
    (row,) = await usage_rows(engine)
    assert row["is_dev_fallback"] is True and row["provider"] == "dev-fallback"


# ---- allowance ---------------------------------------------------------------------------------
async def test_each_successful_call_takes_one_unit_and_a_failed_call_gives_it_back(
    client, emails, engine, app_state, fake_llm
):
    uid = await make_user(client, emails, engine)
    fake_llm.script(REPLY, ProviderUnavailable(), REPLY)
    await run(app_state, uid)
    assert await counter(engine) == 1
    with pytest.raises(ProviderUnavailable):
        await run(app_state, uid)
    assert await counter(engine) == 1  # refunded: the learner got nothing for that call
    await run(app_state, uid)
    assert await counter(engine) == 2
    async with engine.connect() as conn:
        statuses = [
            r[0] for r in await conn.execute(text("SELECT status FROM usage_charges ORDER BY created_at"))
        ]
    assert statuses == ["charged", "refunded", "charged"]


async def test_an_exhausted_allowance_stops_the_call_before_the_provider_is_reached(
    client, emails, engine, app_state, fake_llm
):
    uid = await make_user(client, emails, engine)
    await set_override(engine, uid, '{"ai_text_requests_per_day": 2}')
    fake_llm.script(REPLY, REPLY, REPLY)
    await run(app_state, uid)
    await run(app_state, uid)
    with pytest.raises(QuotaExceeded) as info:
        await run(app_state, uid)
    assert fake_llm.calls == 2  # the third call never reached the provider
    d = info.value.details
    assert (info.value.status_code, d["limit"], d["used"], d["remaining"], d["feature"]) == (
        402,
        2,
        2,
        0,
        "ai_text_requests",
    )
    assert d["resets_at"].startswith(str(datetime.now(UTC).year)) and d["plan"] == "free"
    assert await counter(engine) == 2


async def test_two_simultaneous_requests_cannot_both_take_the_last_unit(
    client, emails, engine, app_state, fake_llm
):
    uid = await make_user(client, emails, engine)
    await set_override(engine, uid, '{"ai_text_requests_per_day": 1}')
    fake_llm.script(REPLY, REPLY)
    outcomes = await asyncio.gather(run(app_state, uid), run(app_state, uid), return_exceptions=True)
    assert sum(isinstance(o, QuotaExceeded) for o in outcomes) == 1
    assert sum(not isinstance(o, Exception) for o in outcomes) == 1
    assert fake_llm.calls == 1 and await counter(engine) == 1


async def test_many_parallel_requests_never_exceed_the_limit(client, emails, engine, app_state, fake_llm):
    uid = await make_user(client, emails, engine)
    await set_override(engine, uid, '{"ai_text_requests_per_day": 5}')
    fake_llm.script(*[REPLY] * 20)
    outcomes = await asyncio.gather(*[run(app_state, uid) for _ in range(20)], return_exceptions=True)
    assert sum(not isinstance(o, Exception) for o in outcomes) == 5
    assert fake_llm.calls == 5 and await counter(engine) == 5


async def test_the_same_source_is_never_charged_twice(client, emails, engine, app_state):
    uid = await make_user(client, emails, engine)
    async with app_state.session_factory() as db:
        first = await QuotaService(db).reserve(
            uid, Feature.AI_TEXT_REQUESTS, 1, source_type="t", source_id="same"
        )
    async with app_state.session_factory() as db:
        second = await QuotaService(db).reserve(
            uid, Feature.AI_TEXT_REQUESTS, 1, source_type="t", source_id="same"
        )
    assert first.used == 1 and second.used == 1 and await counter(engine) == 1


async def test_refund_happens_once_and_never_below_zero(client, emails, engine, app_state):
    uid = await make_user(client, emails, engine)
    async with app_state.session_factory() as db:
        await QuotaService(db).reserve(uid, Feature.AI_TEXT_REQUESTS, 1, source_type="t", source_id="r1")
    results = []
    for _ in range(3):
        async with app_state.session_factory() as db:
            results.append(
                await QuotaService(db).refund(Feature.AI_TEXT_REQUESTS, source_type="t", source_id="r1")
            )
    assert results == [True, False, False] and await counter(engine) == 0
    async with app_state.session_factory() as db:
        assert (
            await QuotaService(db).refund(Feature.AI_TEXT_REQUESTS, source_type="t", source_id="never")
            is False
        )


async def test_allowances_are_per_user_not_shared(client, make_client, emails, engine, app_state):
    a = await make_user(client, emails, engine, "ada@example.com")
    b = await make_user(make_client(), emails, engine, "bob@example.com")
    async with app_state.session_factory() as db:
        await QuotaService(db).reserve(a, Feature.AI_TEXT_REQUESTS, 3, source_type="t", source_id="x")
    async with app_state.session_factory() as db:
        used = {x.feature: x.used for x in await QuotaService(db).allowances(b)}
    assert used["ai_text_requests"] == 0


async def test_monthly_allowance_follows_a_paid_billing_period(client, emails, engine, app_state):
    uid = await make_user(client, emails, engine)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO subscriptions (user_id, plan_id, status, provider, current_period_start, current_period_end) "
                "SELECT :u, p.id, 'active', 'manual', now() - interval '3 days', now() + interval '27 days' FROM subscription_plans p WHERE p.code = 'pro'"
            ),
            {"u": uid},
        )
    async with app_state.session_factory() as db:
        by_feature = {a.feature: a for a in await QuotaService(db).allowances(uid)}
    mock = by_feature["mock_tests"]
    assert mock.limit == 8 and mock.period_key.startswith("p:")  # Pro limit, billing-period key
    assert by_feature["speaking_seconds"].limit == 45 * 60 and by_feature[
        "speaking_seconds"
    ].period_key.startswith("d:")


# ---- cost ceiling ------------------------------------------------------------------------------
async def test_a_user_at_their_monthly_cost_ceiling_is_stopped_and_the_provider_is_not_called(
    client, emails, engine, app_state, fake_llm
):
    uid = await make_user(client, emails, engine)
    await set_override(engine, uid, '{"monthly_cost_ceiling_usd": 0.001}')  # 1000 micro-USD
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO ai_usage_logs (user_id, feature, provider, status, cost_micro_usd) VALUES (:u, 'x', 'fake', 'ok', 1500)"
            ),
            {"u": uid},
        )
    fake_llm.script(REPLY)
    with pytest.raises(Exception) as info:
        await run(app_state, uid)
    assert (
        getattr(info.value, "code", "") == "cost_ceiling_reached"
        and getattr(info.value, "status_code", 0) == 402
    )
    assert fake_llm.calls == 0 and await counter(engine) == 0


async def test_costs_of_unknown_price_do_not_count_toward_the_ceiling(
    client, emails, engine, app_state, fake_llm
):
    uid = await make_user(client, emails, engine)
    await set_override(engine, uid, '{"monthly_cost_ceiling_usd": 0.001}')
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO ai_usage_logs (user_id, feature, provider, status, cost_micro_usd) VALUES (:u, 'x', 'fake', 'ok', NULL)"
            ),
            {"u": uid},
        )
    fake_llm.script(REPLY)
    assert (
        await run(app_state, uid)
    ).value.status == "ok"  # documented: the ceiling only bites once prices are configured
