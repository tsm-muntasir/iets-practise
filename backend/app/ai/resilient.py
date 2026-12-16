"""Wrappers that add retry, circuit breaking and fallback around any LLMProvider.

Retries are per HTTP call, not per structured result, so a transient error on the repair attempt does not
throw away a good first reply and pay for it twice.
"""

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable

from app.ai.interfaces import LLMProvider, LLMRequest, RawCompletion
from app.core.provider_errors import (
    ProviderAuthError,
    ProviderQuotaExhausted,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
)
from app.core.resilience import CircuitBreaker, call_with_resilience

log = logging.getLogger(__name__)

# Failures that mean "this provider cannot serve us right now", so trying another one makes sense.
# A bad request, refusal or invalid output would fail the same way anywhere, so those do not fall back.
FALLBACK_ON = (
    ProviderUnavailable,
    ProviderTimeout,
    ProviderRateLimited,
    ProviderAuthError,
    ProviderQuotaExhausted,
)


class ResilientLLM:
    def __init__(
        self,
        inner: LLMProvider,
        *,
        breaker: CircuitBreaker,
        max_retries: int,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self._inner, self._breaker, self._max_retries = inner, breaker, max_retries
        self._sleep, self._jitter = sleep, jitter
        self.name = inner.name

    async def generate(self, request: LLMRequest) -> RawCompletion:
        return await call_with_resilience(
            lambda: self._inner.generate(request),
            breaker=self._breaker,
            max_retries=self._max_retries,
            sleep=self._sleep,
            jitter=self._jitter,
        )


class FallbackLLM:
    def __init__(self, primary: LLMProvider, secondary: LLMProvider) -> None:
        self._primary, self._secondary = primary, secondary
        self.name = primary.name

    async def generate(self, request: LLMRequest) -> RawCompletion:
        try:
            return await self._primary.generate(request)
        except FALLBACK_ON as exc:
            log.warning(
                "primary LLM failed, using fallback",
                extra={
                    "primary": self._primary.name,
                    "fallback": self._secondary.name,
                    "error_code": exc.code,
                },
            )
            return await self._secondary.generate(request)
