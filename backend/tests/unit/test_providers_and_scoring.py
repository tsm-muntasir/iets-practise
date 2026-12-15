import asyncio
import json
import logging

import pytest

from app.core.logging import JsonFormatter, request_id_var
from app.core.provider_errors import (
    ProviderAuthError,
    ProviderBadRequest,
    ProviderCircuitOpen,
    ProviderRateLimited,
    ProviderTimeout,
)
from app.core.provider_status import (
    Capability,
    ProviderState,
    evaluate_all,
    evaluate_provider_status,
)
from app.core.resilience import CircuitBreaker, call_with_resilience
from app.core.scoring_labels import SCORE_LABEL, overall_band, round_to_half_band

# ---- provider status ---------------------------------------------------------------------------
FULL = {
    "LLM_PROVIDER": "openai",
    "STT_PROVIDER": "deepgram",
    "TTS_PROVIDER": "openai",
    "PRONUNCIATION_PROVIDER": "azure",
    "OPENAI_API_KEY": "sk-x",
    "OPENAI_MODEL_FAST": "m1",
    "OPENAI_MODEL_QUALITY": "m2",
    "OPENAI_TTS_MODEL": "t",
    "OPENAI_TTS_VOICE": "v",
    "DEEPGRAM_API_KEY": "dg",
    "DEEPGRAM_MODEL": "dm",
    "AZURE_SPEECH_KEY": "az",
    "AZURE_SPEECH_REGION": "uksouth",
}


def test_all_configured():
    statuses = evaluate_all(FULL, "production")
    assert all(s.state is ProviderState.CONFIGURED for s in statuses.values())


def test_missing_model_means_not_configured_even_with_key():
    s = {**FULL, "OPENAI_MODEL_FAST": ""}
    status = evaluate_provider_status(Capability.LLM, s, "development")
    assert status.state is ProviderState.NOT_CONFIGURED
    assert status.missing == ("OPENAI_MODEL_FAST",)
    assert not status.usable


def test_empty_environment_is_disabled_not_configured():
    status = evaluate_provider_status(Capability.STT, {}, "development")
    assert status.state is ProviderState.DISABLED


def test_unknown_provider():
    status = evaluate_provider_status(Capability.LLM, {"LLM_PROVIDER": "nope"}, "development")
    assert status.state is ProviderState.UNKNOWN_PROVIDER


def test_dev_fallback_allowed_only_in_development_and_test():
    settings = {"LLM_PROVIDER": "dev-fallback"}
    assert (
        evaluate_provider_status(Capability.LLM, settings, "development").state is ProviderState.DEV_FALLBACK
    )
    assert evaluate_provider_status(Capability.LLM, settings, "test").usable
    for env in ("staging", "production"):
        status = evaluate_provider_status(Capability.LLM, settings, env)
        assert status.state is ProviderState.NOT_CONFIGURED and not status.usable


def test_public_dict_never_contains_secret_values():
    status = evaluate_provider_status(
        Capability.LLM, {**FULL, "OPENAI_API_KEY": "sk-SECRET", "OPENAI_MODEL_FAST": ""}, "production"
    )
    assert "sk-SECRET" not in json.dumps(status.public_dict())
    assert status.public_dict()["missing_settings"] == ["OPENAI_MODEL_FAST"]


# ---- resilience --------------------------------------------------------------------------------
class Recorder:
    def __init__(self):
        self.sleeps: list[float] = []

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)


def flaky(errors, result="ok"):
    queue = list(errors)
    calls = {"n": 0}

    async def op():
        calls["n"] += 1
        if queue:
            raise queue.pop(0)
        return result

    return op, calls


def run(coro):
    return asyncio.run(coro)


def test_retries_transient_errors_then_succeeds():
    rec = Recorder()
    op, calls = flaky([ProviderTimeout(), ProviderRateLimited()])
    assert run(call_with_resilience(op, max_retries=2, sleep=rec.sleep, jitter=lambda: 1.0)) == "ok"
    assert calls["n"] == 3
    assert len(rec.sleeps) == 2 and rec.sleeps[1] > rec.sleeps[0]  # exponential backoff


def test_gives_up_after_max_retries_and_raises_last_error():
    rec = Recorder()
    op, calls = flaky([ProviderTimeout()] * 5)
    with pytest.raises(ProviderTimeout):
        run(call_with_resilience(op, max_retries=2, sleep=rec.sleep))
    assert calls["n"] == 3


def test_bad_request_is_never_retried():
    rec = Recorder()
    op, calls = flaky([ProviderBadRequest()])
    with pytest.raises(ProviderBadRequest):
        run(call_with_resilience(op, max_retries=3, sleep=rec.sleep))
    assert calls["n"] == 1 and rec.sleeps == []


def test_retry_after_is_honoured_but_bounded():
    rec = Recorder()
    op, _ = flaky([ProviderRateLimited(retry_after=3.0)])
    run(
        call_with_resilience(
            op, max_retries=1, base_delay=0.1, max_delay=8, sleep=rec.sleep, jitter=lambda: 1.0
        )
    )
    assert rec.sleeps == [3.0]
    rec2 = Recorder()
    op2, _ = flaky([ProviderRateLimited(retry_after=500.0)])
    run(call_with_resilience(op2, max_retries=1, max_delay=8, sleep=rec2.sleep, jitter=lambda: 1.0))
    assert rec2.sleeps == [8.0]


def test_breaker_opens_after_threshold_and_fails_fast():
    clock = {"t": 0.0}
    breaker = CircuitBreaker("deepgram", failure_threshold=2, cooldown_seconds=30, clock=lambda: clock["t"])
    rec = Recorder()
    op, calls = flaky([ProviderTimeout()] * 10)
    for _ in range(2):
        with pytest.raises(ProviderTimeout):
            run(call_with_resilience(op, breaker=breaker, max_retries=0, sleep=rec.sleep))
    assert breaker.state == "open"
    before = calls["n"]
    with pytest.raises(ProviderCircuitOpen):
        run(call_with_resilience(op, breaker=breaker, max_retries=0, sleep=rec.sleep))
    assert calls["n"] == before  # provider not called while open


def test_breaker_half_open_trial_closes_on_success():
    clock = {"t": 0.0}
    breaker = CircuitBreaker("x", failure_threshold=1, cooldown_seconds=10, clock=lambda: clock["t"])
    op_fail, _ = flaky([ProviderTimeout()])
    with pytest.raises(ProviderTimeout):
        run(call_with_resilience(op_fail, breaker=breaker, max_retries=0))
    assert breaker.state == "open"
    clock["t"] = 11
    assert breaker.state == "half_open"
    op_ok, _ = flaky([])
    assert run(call_with_resilience(op_ok, breaker=breaker, max_retries=0)) == "ok"
    assert breaker.state == "closed"


def test_breaker_half_open_failure_reopens():
    clock = {"t": 0.0}
    breaker = CircuitBreaker("x", failure_threshold=1, cooldown_seconds=10, clock=lambda: clock["t"])
    for _ in range(1):
        with pytest.raises(ProviderTimeout):
            run(call_with_resilience(flaky([ProviderTimeout()])[0], breaker=breaker, max_retries=0))
    clock["t"] = 11
    with pytest.raises(ProviderTimeout):
        run(call_with_resilience(flaky([ProviderTimeout()])[0], breaker=breaker, max_retries=0))
    assert breaker.state == "open"


def test_bad_request_does_not_trip_breaker_but_auth_error_does():
    breaker = CircuitBreaker("x", failure_threshold=2, cooldown_seconds=10)
    for _ in range(5):
        with pytest.raises(ProviderBadRequest):
            run(call_with_resilience(flaky([ProviderBadRequest()])[0], breaker=breaker, max_retries=0))
    assert breaker.state == "closed"
    for _ in range(2):
        with pytest.raises(ProviderAuthError):
            run(call_with_resilience(flaky([ProviderAuthError()])[0], breaker=breaker, max_retries=0))
    assert breaker.state == "open"


# ---- scoring -----------------------------------------------------------------------------------
def test_label_is_the_owner_approved_text():
    assert SCORE_LABEL == "AI-generated practice estimate — not an official IELTS score."


@pytest.mark.parametrize(
    "value,expected",
    [
        (6.0, 6.0),
        (6.124, 6.0),
        (6.125, 6.0),
        (6.25, 6.5),
        (6.374, 6.5),
        (6.75, 7.0),
        (6.74, 6.5),
        (0.0, 0.0),
        (8.9, 9.0),
    ],
)
def test_half_band_rounding_follows_ielts_convention(value, expected):
    assert round_to_half_band(value) == expected


def test_overall_band_from_four_criteria():
    assert overall_band([6.0, 6.5, 6.0, 7.0]) == (6.5, "4_of_4")  # mean 6.375 -> 6.5


def test_unassessed_criterion_is_excluded_not_invented():
    band, basis = overall_band([6.0, 7.0, 6.5, None])
    assert basis == "3_of_4" and band == 6.5  # mean 6.5
    assert overall_band([None, None, None, None]) == (None, "0_of_4")


# ---- logging -----------------------------------------------------------------------------------
def test_json_log_includes_request_id_and_redacts_secrets():
    token = request_id_var.set("req-123")
    try:
        record = logging.LogRecord("t", logging.INFO, __file__, 1, "hello %s", ("w",), None)
        record.api_key = "sk-SECRET"
        record.provider = "openai"
        out = JsonFormatter().format(record)
    finally:
        request_id_var.reset(token)
    data = json.loads(out)
    assert data["msg"] == "hello w" and data["request_id"] == "req-123" and data["provider"] == "openai"
    assert data["api_key"] == "[redacted]"
    assert "sk-SECRET" not in out
