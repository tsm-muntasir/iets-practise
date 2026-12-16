"""OpenAI language model provider, over the Chat Completions HTTP API with httpx.

Written from OpenAI's documented behaviour. It has NOT been run against the live API: no key was
available when it was written. The first run with a real key (use the admin "test provider" call) is
the real test. The request and response shapes it relies on:
  - request: model, messages, max_completion_tokens, response_format {type: json_schema, json_schema:
    {name, schema, strict}}
  - response: choices[0].message.content, choices[0].message.refusal, choices[0].finish_reason,
    usage.prompt_tokens, usage.completion_tokens
  - errors: HTTP 401/403 (key), 429 (rate limit OR out of credit, told apart by error.code), 5xx.

Models are configuration (`OPENAI_MODEL_FAST`, `OPENAI_MODEL_QUALITY`). None is hardcoded.
Retries, timeouts and the circuit breaker are applied by the caller (app/ai/gateway.py).
"""

import time
from typing import Any

import httpx

from app.ai.interfaces import LLMRequest, RawCompletion, Usage
from app.core.provider_errors import (
    AIRefusal,
    ProviderAuthError,
    ProviderBadRequest,
    ProviderQuotaExhausted,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)

DEFAULT_BASE_URL = "https://api.openai.com/v1"
# error.code / error.type values that mean "no credit", not "too fast". Retrying these is pointless.
_QUOTA_MARKERS = ("insufficient_quota", "billing_hard_limit_reached", "billing_not_active")


def _error_fields(response: httpx.Response) -> tuple[str, str]:
    try:
        body = response.json()
        error = body.get("error", {}) if isinstance(body, dict) else {}
        return str(error.get("code") or ""), str(error.get("type") or "")
    except ValueError:
        return "", ""


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("retry-after")
    try:
        value = float(raw) if raw is not None else None
    except ValueError:
        return None
    return value if value is not None and value >= 0 else None


class OpenAILLM:
    name = "openai"

    def __init__(
        self,
        *,
        api_key: str,
        model_fast: str,
        model_quality: str,
        http: httpx.AsyncClient,
        timeout_seconds: float = 30.0,
        base_url: str = DEFAULT_BASE_URL,
    ) -> None:
        self._key = api_key
        self._models = {"fast": model_fast, "quality": model_quality}
        self._http = http
        self._timeout = timeout_seconds
        self._url = f"{base_url.rstrip('/')}/chat/completions"

    def _payload(self, request: LLMRequest, model: str) -> dict[str, Any]:
        return {
            "model": model,
            "messages": [
                {"role": "system", "content": request.system},
                *({"role": m.role, "content": m.content} for m in request.messages),
            ],
            "max_completion_tokens": request.max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": request.schema_name, "schema": request.json_schema, "strict": True},
            },
        }

    async def generate(self, request: LLMRequest) -> RawCompletion:
        model = self._models[request.tier]
        started = time.perf_counter()
        try:
            response = await self._http.post(
                self._url,
                json=self._payload(request, model),
                headers={"Authorization": f"Bearer {self._key}"},
                timeout=self._timeout,
            )
        except httpx.TimeoutException as exc:
            raise ProviderTimeout("OpenAI did not answer in time.", provider=self.name) from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(
                f"OpenAI could not be reached ({type(exc).__name__}).", provider=self.name
            ) from exc

        self._raise_for_status(response)
        try:
            body = response.json()
            choice = body["choices"][0]
            message = choice["message"]
            usage = body.get("usage") or {}
            if not isinstance(message, dict) or not isinstance(usage, dict):
                raise TypeError("unexpected shape")
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise ProviderUnavailable(
                "OpenAI returned a reply in an unexpected format.", provider=self.name
            ) from exc

        if message.get("refusal"):
            raise AIRefusal("The model declined to answer.", provider=self.name)
        if choice.get("finish_reason") == "content_filter":
            raise AIRefusal("The reply was blocked by a content filter.", provider=self.name)

        return RawCompletion(
            text=message.get("content") or "",
            usage=Usage(int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)),
            provider=self.name,
            model=str(body.get("model") or model),
            latency_ms=int((time.perf_counter() - started) * 1000),
            finish_reason=choice.get("finish_reason"),
        )

    def _raise_for_status(self, response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return
        code, kind = _error_fields(response)
        if status in (401, 403):
            raise ProviderAuthError("OpenAI rejected the API key or its permissions.", provider=self.name)
        if status == 429:
            if any(marker in (code, kind) for marker in _QUOTA_MARKERS):
                raise ProviderQuotaExhausted(
                    "The OpenAI account is out of credit or at its spend limit.", provider=self.name
                )
            raise ProviderRateLimited(
                "OpenAI is rate limiting requests.", provider=self.name, retry_after=_retry_after(response)
            )
        if status in (408, 409, 425) or status >= 500:
            raise ProviderUnavailable(
                f"OpenAI had a problem (HTTP {status}).",
                provider=self.name,
                retry_after=_retry_after(response),
            )
        # Remaining 4xx: our request is wrong (bad model name, unsupported schema, too long). Not retryable.
        raise ProviderBadRequest(
            f"OpenAI rejected the request (HTTP {status}, {code or kind or 'no code'}).", provider=self.name
        )
