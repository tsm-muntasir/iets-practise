import json

import pytest

pytest.importorskip("httpx")
pytest.importorskip("respx")

import httpx  # noqa: E402
import respx  # noqa: E402

from app.ai.interfaces import ChatMessage, LLMRequest  # noqa: E402
from app.ai.providers.openai_llm import OpenAILLM  # noqa: E402
from app.core.provider_errors import (  # noqa: E402
    AIRefusal,
    ProviderAuthError,
    ProviderBadRequest,
    ProviderQuotaExhausted,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)

URL = "https://api.openai.com/v1/chat/completions"
KEY = "sk-test-SECRET-key"


def make(http: httpx.AsyncClient) -> OpenAILLM:
    return OpenAILLM(api_key=KEY, model_fast="fast-m", model_quality="quality-m", http=http)


def req(tier="fast") -> LLMRequest:
    return LLMRequest(
        system="sys",
        messages=[ChatMessage("user", "hi")],
        json_schema={"type": "object", "properties": {}},
        schema_name="demo_v1",
        tier=tier,
        max_tokens=50,
    )


def ok_body(content='{"status":"ok"}', finish="stop", **message):
    return {
        "model": "fast-m-2026",
        "choices": [{"finish_reason": finish, "message": {"content": content, **message}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3},
    }


@respx.mock
async def test_request_has_the_documented_shape_and_the_key_only_in_the_header():
    route = respx.post(URL).mock(return_value=httpx.Response(200, json=ok_body()))
    async with httpx.AsyncClient() as http:
        await make(http).generate(req())
    sent = route.calls.last.request
    body = json.loads(sent.content)
    assert sent.headers["authorization"] == f"Bearer {KEY}" and KEY not in sent.content.decode()
    assert body["model"] == "fast-m" and body["max_completion_tokens"] == 50
    assert (
        body["messages"][0] == {"role": "system", "content": "sys"} and body["messages"][1]["role"] == "user"
    )
    assert body["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "demo_v1", "schema": {"type": "object", "properties": {}}, "strict": True},
    }


@respx.mock
async def test_tier_selects_the_configured_model_and_the_reported_model_is_recorded():
    route = respx.post(URL).mock(return_value=httpx.Response(200, json=ok_body()))
    async with httpx.AsyncClient() as http:
        quality = await make(http).generate(req("quality"))
    assert json.loads(route.calls.last.request.content)["model"] == "quality-m"
    assert quality.model == "fast-m-2026" and quality.provider == "openai"  # what the vendor says it ran
    assert (quality.usage.input_tokens, quality.usage.output_tokens, quality.finish_reason) == (12, 3, "stop")


@respx.mock
async def test_missing_usage_counts_as_zero_not_an_error():
    body = ok_body()
    del body["usage"]
    respx.post(URL).mock(return_value=httpx.Response(200, json=body))
    async with httpx.AsyncClient() as http:
        out = await make(http).generate(req())
    assert (out.usage.input_tokens, out.usage.output_tokens) == (0, 0)


@respx.mock
async def test_refusal_and_content_filter_are_refusals_not_empty_successes():
    async with httpx.AsyncClient() as http:
        respx.post(URL).mock(
            return_value=httpx.Response(200, json=ok_body(content=None, refusal="I cannot help"))
        )
        with pytest.raises(AIRefusal):
            await make(http).generate(req())
        respx.post(URL).mock(return_value=httpx.Response(200, json=ok_body(finish="content_filter")))
        with pytest.raises(AIRefusal):
            await make(http).generate(req())


@respx.mock
@pytest.mark.parametrize("status", [401, 403])
async def test_rejected_keys_are_auth_errors_that_are_not_retried(status):
    respx.post(URL).mock(
        return_value=httpx.Response(
            status, json={"error": {"message": f"bad key {KEY}", "code": "invalid_api_key"}}
        )
    )
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderAuthError) as info:
            await make(http).generate(req())
    assert info.value.retryable is False and KEY not in str(
        info.value
    )  # vendor text is never copied into our errors


@respx.mock
async def test_a_429_for_speed_is_retryable_with_the_retry_after_value():
    respx.post(URL).mock(
        return_value=httpx.Response(
            429,
            headers={"retry-after": "7"},
            json={"error": {"code": "rate_limit_exceeded", "type": "requests"}},
        )
    )
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderRateLimited) as info:
            await make(http).generate(req())
    assert info.value.retryable is True and info.value.retry_after == 7.0


@respx.mock
@pytest.mark.parametrize(
    "body",
    [
        {"error": {"code": "insufficient_quota", "type": "insufficient_quota"}},
        {"error": {"type": "billing_hard_limit_reached"}},
    ],
)
async def test_a_429_for_billing_is_quota_exhaustion_and_is_never_retried(body):
    respx.post(URL).mock(return_value=httpx.Response(429, json=body))
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderQuotaExhausted) as info:
            await make(http).generate(req())
    assert info.value.retryable is False


@respx.mock
@pytest.mark.parametrize("status", [500, 502, 503, 504])
async def test_server_errors_are_retryable_unavailability(status):
    respx.post(URL).mock(return_value=httpx.Response(status, text="<html>upstream detail</html>"))
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderUnavailable) as info:
            await make(http).generate(req())
    assert info.value.retryable is True and "upstream detail" not in str(info.value)


@respx.mock
@pytest.mark.parametrize("status", [400, 404, 422])
async def test_other_client_errors_mean_our_request_is_wrong_and_are_not_retried(status):
    respx.post(URL).mock(return_value=httpx.Response(status, json={"error": {"code": "model_not_found"}}))
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderBadRequest) as info:
            await make(http).generate(req())
    assert info.value.retryable is False and "model_not_found" in str(info.value)


@respx.mock
async def test_timeouts_and_connection_failures_are_mapped():
    async with httpx.AsyncClient() as http:
        respx.post(URL).mock(side_effect=httpx.ReadTimeout("slow"))
        with pytest.raises(ProviderTimeout):
            await make(http).generate(req())
        respx.post(URL).mock(side_effect=httpx.ConnectError("dns"))
        with pytest.raises(ProviderUnavailable):
            await make(http).generate(req())


@respx.mock
@pytest.mark.parametrize("payload", [{"choices": []}, {"nope": 1}, {"choices": [{"message": None}]}])
async def test_unexpected_response_shapes_are_unavailability_not_crashes(payload):
    respx.post(URL).mock(return_value=httpx.Response(200, json=payload))
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderUnavailable):
            await make(http).generate(req())


@respx.mock
async def test_non_json_success_body_is_unavailability():
    respx.post(URL).mock(return_value=httpx.Response(200, text="not json"))
    async with httpx.AsyncClient() as http:
        with pytest.raises(ProviderUnavailable):
            await make(http).generate(req())
