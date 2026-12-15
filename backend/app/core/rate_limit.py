"""Sliding-window rate limiting with interchangeable backends.

`InMemoryRateLimiter` is for tests and single-process development. `RedisRateLimiter`
is used in staging and production, where several worker processes must share counts.
Time is injectable so behaviour can be tested without sleeping.
"""

import math
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    remaining: int
    retry_after_seconds: int


class RateLimiter(Protocol):
    async def hit(self, key: str, limit: int, window_seconds: int) -> RateLimitResult: ...

    async def reset(self, key: str) -> None: ...


class InMemoryRateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._events: dict[str, deque[float]] = defaultdict(deque)

    async def hit(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        now = self._clock()
        events = self._events[key]
        while events and events[0] <= now - window_seconds:
            events.popleft()
        if len(events) >= limit:
            retry = math.ceil(events[0] + window_seconds - now)
            return RateLimitResult(False, 0, max(retry, 1))
        events.append(now)
        return RateLimitResult(True, limit - len(events), 0)

    async def reset(self, key: str) -> None:
        self._events.pop(key, None)


# Atomic sliding window log. Times are in milliseconds.
_LUA_SLIDING_WINDOW = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]
redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
local count = redis.call('ZCARD', key)
if count >= limit then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  return {0, count, tonumber(oldest[2])}
end
redis.call('ZADD', key, now, member)
redis.call('PEXPIRE', key, window)
return {1, count + 1, 0}
"""


class RedisRateLimiter:
    def __init__(self, client: Any, prefix: str = "rl:") -> None:
        self._client = client
        self._prefix = prefix
        self._script = client.register_script(_LUA_SLIDING_WINDOW)

    async def hit(self, key: str, limit: int, window_seconds: int) -> RateLimitResult:
        now_ms = int(time.time() * 1000)
        window_ms = window_seconds * 1000
        allowed, count, oldest = await self._script(
            keys=[self._prefix + key],
            args=[now_ms, window_ms, limit, f"{now_ms}-{uuid.uuid4().hex[:8]}"],
        )
        if int(allowed) == 1:
            return RateLimitResult(True, max(limit - int(count), 0), 0)
        retry = math.ceil((int(oldest) + window_ms - now_ms) / 1000)
        return RateLimitResult(False, 0, max(retry, 1))

    async def reset(self, key: str) -> None:
        await self._client.delete(self._prefix + key)
