"""Short-lived key/value storage (OAuth state, one-time tickets).

`pop` is atomic get-and-delete so a value can be redeemed once.
"""

import time
from collections.abc import Callable
from typing import Any, Protocol


class KeyValueStore(Protocol):
    async def set(self, key: str, value: str, ttl_seconds: int) -> None: ...

    async def pop(self, key: str) -> str | None: ...


class InMemoryKeyValueStore:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._data: dict[str, tuple[str, float]] = {}

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self._data[key] = (value, self._clock() + ttl_seconds)

    async def pop(self, key: str) -> str | None:
        item = self._data.pop(key, None)
        if item is None:
            return None
        value, expires = item
        return value if self._clock() < expires else None


class RedisKeyValueStore:
    def __init__(self, client: Any, prefix: str = "kv:") -> None:
        self._client = client
        self._prefix = prefix

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        await self._client.set(self._prefix + key, value, ex=ttl_seconds)

    async def pop(self, key: str) -> str | None:
        value = await self._client.getdel(self._prefix + key)
        if value is None:
            return None
        return value.decode("utf-8") if isinstance(value, bytes) else str(value)
