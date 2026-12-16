import pytest

pytest.importorskip("pydantic")

from app.ai.interfaces import ChatMessage, LLMRequest  # noqa: E402
from app.ai.resilient import FallbackLLM, ResilientLLM  # noqa: E402
from app.core.provider_errors import (  # noqa: E402
    AIRefusal,
    ProviderAuthError,
    ProviderBadRequest,
    ProviderCircuitOpen,
    ProviderQuotaExhausted,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.core.resilience import CircuitBreaker  # noqa: E402
from tests.support.fakes import FakeLLM  # noqa: E402

REQ = LLMRequest(
    system="s",
    messages=[ChatMessage("user", "u")],
    json_schema={},
    schema_name="n",
    tier="fast",
    max_tokens=10,
)


async def no_sleep(_: float) -> None:
    return None


def resilient(inner, retries=2, threshold=5) -> ResilientLLM:
    return ResilientLLM(
        inner,
        breaker=CircuitBreaker("t", failure_threshold=threshold, cooldown_seconds=60),
        max_retries=retries,
        sleep=no_sleep,
        jitter=lambda: 1.0,
    )


async def test_transient_errors_are_retried_then_succeed():
    inner = FakeLLM(ProviderTimeout(), ProviderRateLimited(), "ok")
    out = await resilient(inner).generate(REQ)
    assert out.text == "ok" and inner.calls == 3


async def test_retries_stop_at_the_configured_budget():
    inner = FakeLLM(*[ProviderUnavailable()] * 5)
    with pytest.raises(ProviderUnavailable):
        await resilient(inner, retries=2).generate(REQ)
    assert inner.calls == 3


@pytest.mark.parametrize(
    "error", [ProviderBadRequest(), ProviderAuthError(), ProviderQuotaExhausted(), AIRefusal()]
)
async def test_errors_that_cannot_be_fixed_by_waiting_are_not_retried(error):
    inner = FakeLLM(error)
    with pytest.raises(type(error)):
        await resilient(inner).generate(REQ)
    assert inner.calls == 1


async def test_repeated_failures_open_the_breaker_and_later_calls_do_not_reach_the_provider():
    inner = FakeLLM(*[ProviderUnavailable()] * 10)
    r = resilient(inner, retries=0, threshold=2)
    for _ in range(2):
        with pytest.raises(ProviderUnavailable):
            await r.generate(REQ)
    before = inner.calls
    with pytest.raises(ProviderCircuitOpen):
        await r.generate(REQ)
    assert inner.calls == before


async def test_fallback_is_used_when_the_primary_cannot_serve():
    for error in (
        ProviderUnavailable(),
        ProviderTimeout(),
        ProviderRateLimited(),
        ProviderAuthError(),
        ProviderQuotaExhausted(),
        ProviderCircuitOpen(),
    ):
        primary, secondary = FakeLLM(error, name="a"), FakeLLM("from-b", name="b")
        out = await FallbackLLM(primary, secondary).generate(REQ)
        assert out.text == "from-b" and out.provider == "b", type(error).__name__


async def test_fallback_is_not_used_for_errors_that_would_repeat_anywhere():
    for error in (ProviderBadRequest(), AIRefusal()):
        primary, secondary = FakeLLM(error), FakeLLM("never")
        with pytest.raises(type(error)):
            await FallbackLLM(primary, secondary).generate(REQ)
        assert secondary.calls == 0


async def test_fallback_not_called_when_primary_works_and_its_failure_surfaces_if_it_fails_too():
    primary, secondary = FakeLLM("a"), FakeLLM("b")
    assert (await FallbackLLM(primary, secondary).generate(REQ)).text == "a" and secondary.calls == 0
    with pytest.raises(ProviderTimeout):
        await FallbackLLM(FakeLLM(ProviderUnavailable()), FakeLLM(ProviderTimeout())).generate(REQ)
