"""The cost model report. Prices in these tests are made-up numbers, used only to check the arithmetic."""

import pytest
from sqlalchemy import text

from tests.integration.helpers import API, signed_in
from tests.integration.payments_helpers import get, put, scalar, user_with_role
from tests.integration.test_ielts_exam import full_test

pytestmark = pytest.mark.db

# feature, capability, provider, input tokens, output tokens, audio seconds, characters, cost (micro-USD), status
ROWS = [
    ("ielts_evaluation", "llm", "openai", 1000, 500, None, None, 3000, "ok"),
    ("tutor_turn", "llm", "openai", 100, 50, None, None, None, "ok"),
    ("ielts_transcribe", "stt", "deepgram", 0, 0, 120, None, None, "ok"),
    ("ielts_transcribe", "stt", "deepgram", 0, 0, 120, None, None, "ok"),
    ("ielts_transcribe", "stt", "deepgram", 0, 0, 60, None, None, "error"),
    ("tutor_speech", "tts", "openai", 0, 0, None, 2000, None, "ok"),
]


async def seed_usage(engine, extra_old_row: bool = False) -> None:
    async with engine.begin() as conn:
        for f, cap, prov, i, o, secs, chars, cost, status in ROWS:
            await conn.execute(
                text(
                    "INSERT INTO ai_usage_logs (feature, capability, provider, input_tokens, output_tokens, "
                    "audio_seconds, characters, cost_micro_usd, status) "
                    "VALUES (:f, :c, :p, :i, :o, :s, :ch, :co, :st)"
                ),
                {
                    "f": f,
                    "c": cap,
                    "p": prov,
                    "i": i,
                    "o": o,
                    "s": secs,
                    "ch": chars,
                    "co": cost,
                    "st": status,
                },
            )
        if extra_old_row:
            await conn.execute(
                text(
                    "INSERT INTO ai_usage_logs (feature, capability, provider, status, cost_micro_usd, created_at) "
                    "VALUES ('old_feature', 'llm', 'openai', 'ok', 999, now() - interval '40 days')"
                )
            )


def feature(report, name):
    return next(f for f in report["by_feature"] if f["feature"] == name)


async def admin_token(client, emails, engine):
    return await user_with_role(client, emails, engine, "admin@example.com", "admin")


async def test_without_speech_prices_speech_cost_is_unknown_and_never_zero(client, emails, engine):
    admin = await admin_token(client, emails, engine)
    await seed_usage(engine)
    report = (await get(client, admin, "/admin/costs?days=30")).json()
    assert report["speech_pricing_configured"] is False
    stt = feature(report, "ielts_transcribe")
    assert (stt["calls"], stt["ok_calls"], stt["audio_seconds"]) == (
        3,
        2,
        240,
    )  # the failed call is not billed time
    assert stt["speech_estimated_cost_micro_usd"] == 0 and stt["calls_with_unknown_cost"] == 2
    assert feature(report, "tutor_speech")["calls_with_unknown_cost"] == 1
    assert feature(report, "tutor_turn")["calls_with_unknown_cost"] == 1
    assert feature(report, "ielts_evaluation")["known_cost_micro_usd"] == 3000
    totals = report["totals"]
    assert totals["known_cost_micro_usd"] == 3000 and totals["calls_with_unknown_cost"] == 4
    assert (
        report["mock_test"]["average_cost_micro_usd"] is None
        and report["mock_test"]["average_is_complete"] is False
    )
    assert any("never zero" in n for n in report["notes"])


async def test_speech_prices_turn_logged_seconds_and_characters_into_a_cost(client, emails, engine):
    admin = await admin_token(client, emails, engine)
    await seed_usage(engine)
    saved = await put(
        client,
        admin,
        "/admin/system/speech-pricing",
        {
            "entries": [
                {
                    "provider": "deepgram",
                    "capability": "stt",
                    "usd_per_unit": "0.60",
                    "effective_from": "2020-01-01",
                },
                {
                    "provider": "openai",
                    "capability": "tts",
                    "usd_per_unit": "15",
                    "effective_from": "2020-01-01",
                },
            ]
        },
    )
    assert saved.status_code == 200 and saved.json()["configured"] is True
    report = (await get(client, admin, "/admin/costs")).json()
    assert report["speech_pricing_configured"] is True
    stt, tts = feature(report, "ielts_transcribe"), feature(report, "tutor_speech")
    assert stt["speech_estimated_cost_micro_usd"] == 2_400_000  # 240 s = 4 min at 0.60 USD a minute
    assert stt["calls_with_unknown_cost"] == 0
    assert tts["speech_estimated_cost_micro_usd"] == 30_000  # 2,000 characters at 15 USD per million
    assert tts["calls_with_unknown_cost"] == 0
    assert (
        feature(report, "tutor_turn")["calls_with_unknown_cost"] == 1
    )  # a missing language-model price stays unknown
    assert report["totals"]["speech_estimated_cost_micro_usd"] == 2_430_000


async def test_a_speech_price_that_started_later_does_not_reprice_earlier_calls(client, emails, engine):
    admin = await admin_token(client, emails, engine)
    await seed_usage(engine)
    await put(
        client,
        admin,
        "/admin/system/speech-pricing",
        {
            "entries": [
                {
                    "provider": "deepgram",
                    "capability": "stt",
                    "usd_per_unit": "1",
                    "effective_from": "2999-01-01",
                }
            ]
        },
    )
    report = (await get(client, admin, "/admin/costs")).json()
    assert feature(report, "ielts_transcribe")["speech_estimated_cost_micro_usd"] == 0


async def test_only_the_requested_window_is_counted(client, emails, engine):
    admin = await admin_token(client, emails, engine)
    await seed_usage(engine, extra_old_row=True)
    month = (await get(client, admin, "/admin/costs?days=30")).json()
    year = (await get(client, admin, "/admin/costs?days=365")).json()
    assert all(f["feature"] != "old_feature" for f in month["by_feature"])
    assert feature(year, "old_feature")["known_cost_micro_usd"] == 999
    assert (await get(client, admin, "/admin/costs?days=0")).status_code == 422
    assert (await get(client, admin, "/admin/costs?days=400")).status_code == 422


async def test_speech_prices_are_validated_audited_and_read_back(client, emails, engine):
    admin = await admin_token(client, emails, engine)
    assert (await get(client, admin, "/admin/system/speech-pricing")).json() == {
        "entries": [],
        "configured": False,
    }
    entry = {
        "provider": "Deepgram",
        "capability": "stt",
        "usd_per_unit": "0.60",
        "effective_from": "2026-01-01",
    }
    for bad in (
        {**entry, "usd_per_unit": "-1"},
        {**entry, "usd_per_unit": "free"},
        {**entry, "capability": "llm"},
        {**entry, "effective_from": "January"},
    ):
        assert (
            await put(client, admin, "/admin/system/speech-pricing", {"entries": [bad]})
        ).status_code == 422
    duplicate = await put(client, admin, "/admin/system/speech-pricing", {"entries": [entry, entry]})
    assert duplicate.status_code == 422 and duplicate.json()["error"]["code"] == "invalid_pricing"
    assert (await put(client, admin, "/admin/system/speech-pricing", {"entries": [entry]})).status_code == 200
    stored = (await get(client, admin, "/admin/system/speech-pricing")).json()
    assert stored["entries"] == [{**entry, "provider": "deepgram", "usd_per_unit": "0.6"}]
    assert (
        await scalar(engine, "SELECT count(*) FROM audit_logs WHERE action = 'admin.speech_pricing_updated'")
        == 1
    )


async def test_the_cost_report_and_prices_are_for_system_administrators_only(client, emails, engine):
    learner = await signed_in(client, emails, "a@example.com")
    support = await user_with_role(client, emails, engine, "support@example.com", "support")
    for path in ("/admin/costs", "/admin/system/speech-pricing"):
        assert (await client.get(f"{API}{path}")).status_code == 401
        assert (await get(client, learner, path)).status_code == 403
        assert (await get(client, support, path)).status_code == 403
    body = {"entries": []}
    assert (await put(client, learner, "/admin/system/speech-pricing", body)).status_code == 403
    assert (await put(client, support, "/admin/system/speech-pricing", body)).status_code == 403


async def test_the_cost_of_a_mock_test_is_averaged_only_once_every_call_in_it_has_a_price(
    client, emails, engine, fake_llm
):
    admin = await admin_token(client, emails, engine)
    learner = await signed_in(client, emails, "a@example.com")
    await full_test(client, learner, fake_llm)

    before = (await get(client, admin, "/admin/costs")).json()
    assert before["mock_test"]["reports_ready"] == 1
    assert before["mock_test"]["calls_with_unknown_cost"] > 0
    assert before["mock_test"]["average_cost_micro_usd"] is None  # nothing is priced yet

    # Price the language-model calls (as the price table would) and the speech provider the test used.
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE ai_usage_logs SET cost_micro_usd = 5000 WHERE capability = 'llm'"))
    await put(
        client,
        admin,
        "/admin/system/speech-pricing",
        {
            "entries": [
                {
                    "provider": "fake-stt",
                    "capability": "stt",
                    "usd_per_unit": "6",
                    "effective_from": "2020-01-01",
                }
            ]
        },
    )
    after = (await get(client, admin, "/admin/costs")).json()
    transcribe, evaluation = feature(after, "ielts_transcribe"), feature(after, "ielts_evaluation")
    assert transcribe["calls"] == 14 and transcribe["audio_seconds"] > 0
    expected = evaluation["known_cost_micro_usd"] + transcribe["audio_seconds"] * 100_000  # 6 USD a minute
    mock = after["mock_test"]
    assert mock["calls_with_unknown_cost"] == 0 and mock["average_is_complete"] is True
    assert mock["cost_micro_usd"] == expected and mock["average_cost_micro_usd"] == expected
