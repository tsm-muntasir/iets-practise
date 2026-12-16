from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from app.core.entitlements import (
    DEFAULT_PLAN_ENTITLEMENTS,
    KEY_SPECS,
    resolve_entitlements,
    validate_entitlements,
)
from app.core.quota import (
    Allowance,
    billing_period_key,
    calendar_month_period_key,
    calendar_month_resets_at,
    daily_period_key,
    daily_resets_at,
    minutes_to_seconds,
    round_up_seconds,
)


# ---- entitlements -----------------------------------------------------------------------------
@pytest.mark.parametrize("plan", ["free", "pro", "premium"])
def test_seed_values_are_valid(plan):
    assert validate_entitlements(DEFAULT_PLAN_ENTITLEMENTS[plan]) == []


def test_owner_approved_limits():
    free, pro, premium = (DEFAULT_PLAN_ENTITLEMENTS[p] for p in ("free", "pro", "premium"))
    assert (
        free["speaking_minutes_per_day"],
        pro["speaking_minutes_per_day"],
        premium["speaking_minutes_per_day"],
    ) == (10, 45, 120)
    assert (free["mock_tests_per_month"], pro["mock_tests_per_month"], premium["mock_tests_per_month"]) == (
        1,
        8,
        20,
    )
    assert free["pronunciation_lab"] is False and pro["pronunciation_lab"] and premium["pronunciation_lab"]
    assert premium["study_plan"] and premium["priority_processing"]
    assert not pro["study_plan"]


def test_no_ai_metered_key_is_unlimited():
    for plan in DEFAULT_PLAN_ENTITLEMENTS.values():
        for key in ("speaking_minutes_per_day", "mock_tests_per_month", "ai_text_requests_per_day"):
            assert isinstance(plan[key], int) and plan[key] > 0


def test_every_spec_key_is_seeded_for_every_plan():
    for plan in DEFAULT_PLAN_ENTITLEMENTS.values():
        assert set(plan) == set(KEY_SPECS)


def test_validation_rejects_bad_values():
    base = dict(DEFAULT_PLAN_ENTITLEMENTS["free"])
    assert validate_entitlements({**base, "speaking_minutes_per_day": -1})
    assert validate_entitlements({**base, "speaking_minutes_per_day": None})  # AI-metered, not nullable
    assert validate_entitlements({**base, "speaking_minutes_per_day": True})  # bool is not an int here
    assert validate_entitlements({**base, "report_detail": "huge"})
    assert validate_entitlements({**base, "pronunciation_lab": "yes"})
    assert validate_entitlements({**base, "unknown_key": 1})
    missing = dict(base)
    del missing["study_plan"]
    assert validate_entitlements(missing)
    assert validate_entitlements(missing, partial=True) == []


def test_override_beats_plan_and_cap_beats_override():
    plan = DEFAULT_PLAN_ENTITLEMENTS["pro"]
    assert resolve_entitlements(plan)["speaking_minutes_per_day"] == 45
    assert resolve_entitlements(plan, {"speaking_minutes_per_day": 60})["speaking_minutes_per_day"] == 60
    capped = resolve_entitlements(plan, {"speaking_minutes_per_day": 60}, {"speaking_minutes_per_day": 50})
    assert capped["speaking_minutes_per_day"] == 50
    # a cap never raises a lower value
    assert (
        resolve_entitlements(plan, None, {"speaking_minutes_per_day": 500})["speaking_minutes_per_day"] == 45
    )


def test_cap_applies_to_nullable_numeric_key_and_ignores_non_numeric():
    plan = DEFAULT_PLAN_ENTITLEMENTS["free"]
    assert (
        resolve_entitlements(plan, None, {"monthly_cost_ceiling_usd": 5.0})["monthly_cost_ceiling_usd"] == 5.0
    )
    assert resolve_entitlements(plan, None, {"pronunciation_lab": True})["pronunciation_lab"] is False


def test_resolution_does_not_mutate_inputs():
    plan = dict(DEFAULT_PLAN_ENTITLEMENTS["free"])
    before = dict(plan)
    resolve_entitlements(plan, {"speaking_minutes_per_day": 99}, {"speaking_minutes_per_day": 5})
    assert plan == before


def test_unknown_override_keys_are_ignored():
    plan = DEFAULT_PLAN_ENTITLEMENTS["free"]
    assert "evil" not in resolve_entitlements(plan, {"evil": 1})


# ---- quota periods ----------------------------------------------------------------------------
def test_daily_key_uses_utc_not_local_time():
    dhaka = timezone(timedelta(hours=6))
    # 02:00 on the 16th in Dhaka is still the 15th in UTC
    assert daily_period_key(datetime(2026, 12, 16, 2, 0, tzinfo=dhaka)) == "d:2026-12-15"
    new_york = timezone(timedelta(hours=-5))
    assert daily_period_key(datetime(2026, 12, 15, 23, 30, tzinfo=new_york)) == "d:2026-12-16"


def test_changing_timezone_cannot_change_period():
    instant = datetime(2026, 12, 15, 18, 0, tzinfo=UTC)
    for hours in (-12, -5, 0, 6, 14):
        local = instant.astimezone(timezone(timedelta(hours=hours)))
        assert daily_period_key(local) == daily_period_key(instant)


def test_daily_reset_is_next_utc_midnight():
    assert daily_resets_at(datetime(2026, 12, 15, 18, 0, tzinfo=UTC)) == datetime(2026, 12, 16, tzinfo=UTC)
    assert daily_resets_at(datetime(2026, 12, 31, 23, 59, tzinfo=UTC)) == datetime(2027, 1, 1, tzinfo=UTC)


def test_month_keys_and_rollover():
    assert calendar_month_period_key(datetime(2026, 12, 15, tzinfo=UTC)) == "m:2026-12"
    assert calendar_month_resets_at(datetime(2026, 12, 15, tzinfo=UTC)) == datetime(2027, 1, 1, tzinfo=UTC)
    assert calendar_month_resets_at(datetime(2026, 2, 28, tzinfo=UTC)) == datetime(2026, 3, 1, tzinfo=UTC)


def test_billing_period_key():
    assert billing_period_key("abc", date(2026, 12, 1)) == "p:abc:2026-12-01"


def test_naive_datetime_is_rejected():
    with pytest.raises(ValueError):
        daily_period_key(datetime(2026, 12, 15))


def test_round_up_seconds():
    assert [round_up_seconds(x) for x in (0, -5, 1, 999, 1000, 1001)] == [0, 0, 1, 1, 1, 2]
    assert minutes_to_seconds(10) == 600


def test_allowance_arithmetic_and_warnings():
    reset = datetime(2026, 12, 16, tzinfo=UTC)

    def make(used):
        return Allowance("speaking_seconds", 600, used, "d:2026-12-15", reset)

    assert make(0).remaining == 600 and make(0).warning is None
    assert make(479).warning is None
    assert make(480).warning == "near_limit"
    assert make(600).warning == "exhausted" and make(600).remaining == 0
    assert make(700).remaining == 0  # never negative
    assert Allowance("x", 0, 0, "k", reset).warning == "exhausted"


# ---- provider error mapping --------------------------------------------------------------------
def test_provider_errors_map_to_safe_messages_that_never_expose_vendor_detail():
    from app.core import provider_errors as pe
    from app.core.errors import map_provider_error

    secret = "sk-SECRET vendor said: internal host 10.0.0.5"
    cases = {
        pe.ProviderNotConfigured(secret): (503, "ai_not_configured"),
        pe.AIRefusal(secret): (422, "ai_refused"),
        pe.AIOutputInvalid(secret): (502, "ai_output_invalid"),
        pe.AIOutputTruncated(secret): (502, "ai_output_invalid"),
        pe.ProviderBadRequest(secret): (502, "ai_error"),
        pe.ProviderUnavailable(secret): (503, "ai_unavailable"),
        pe.ProviderTimeout(secret): (503, "ai_unavailable"),
        pe.ProviderRateLimited(secret): (503, "ai_unavailable"),
        pe.ProviderAuthError(secret): (503, "ai_unavailable"),
        pe.ProviderQuotaExhausted(secret): (503, "ai_unavailable"),
        pe.ProviderCircuitOpen(secret): (503, "ai_unavailable"),
    }
    for error, (status, code) in cases.items():
        got_status, got_code, message = map_provider_error(error)
        assert (got_status, got_code) == (status, code), type(error).__name__
        assert "SECRET" not in message and "10.0.0.5" not in message
