"""Retry with backoff and a circuit breaker for outbound provider calls.

Standard library only. Clocks and sleeping are injectable so tests run instantly.
Only errors marked `retryable` are retried, and only up to `max_retries` times. Callers
must only wrap idempotent operations.
"""

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from app.core.provider_errors import (
    ProviderAuthError,
    ProviderCircuitOpen,
    ProviderError,
    ProviderQuotaExhausted,
)

T = TypeVar("T")
log = logging.getLogger(__name__)


class CircuitBreaker:
    """Opens after `failure_threshold` consecutive failures, for `cooldown_seconds`.

    After the cool-down one trial call is allowed (half-open). Success closes the circuit,
    and failure re-opens it.
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 5,
        cooldown_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.cooldown_seconds = cooldown_seconds
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None
        self._trial_in_flight = False

    @property
    def state(self) -> str:
        if self._opened_at is None:
            return "closed"
        if self._clock() - self._opened_at >= self.cooldown_seconds:
            return "half_open"
        return "open"

    def before_call(self) -> None:
        state = self.state
        if state == "open":
            raise ProviderCircuitOpen(f"{self.name} circuit is open", provider=self.name)
        if state == "half_open":
            if self._trial_in_flight:
                raise ProviderCircuitOpen(f"{self.name} circuit is half-open", provider=self.name)
            self._trial_in_flight = True

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None
        self._trial_in_flight = False

    def record_failure(self) -> None:
        self._trial_in_flight = False
        self._failures += 1
        if self._failures >= self.failure_threshold or self._opened_at is not None:
            self._opened_at = self._clock()


async def call_with_resilience(
    operation: Callable[[], Awaitable[T]],
    *,
    breaker: CircuitBreaker | None = None,
    max_retries: int = 2,
    base_delay: float = 0.5,
    max_delay: float = 8.0,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    jitter: Callable[[], float] = random.random,
) -> T:
    attempt = 0
    while True:
        if breaker is not None:
            breaker.before_call()
        try:
            result = await operation()
        except ProviderError as exc:
            if breaker is not None:
                if exc.retryable or isinstance(exc, ProviderAuthError | ProviderQuotaExhausted):
                    # Unusable for us: down, throttling, key rejected, or account out of credit.
                    breaker.record_failure()
                else:
                    # The provider answered. A bad request is our input, not an outage.
                    breaker.record_success()
            if not exc.retryable or attempt >= max_retries:
                raise
            delay = (
                exc.retry_after if exc.retry_after is not None else min(max_delay, base_delay * 2**attempt)
            )
            delay = min(max_delay, delay) * (0.5 + jitter() / 2)
            log.warning(
                "provider call failed, retrying",
                extra={
                    "provider": exc.provider,
                    "error_code": exc.code,
                    "attempt": attempt + 1,
                    "delay": round(delay, 2),
                },
            )
            await sleep(delay)
            attempt += 1
        else:
            if breaker is not None:
                breaker.record_success()
            return result
