import asyncio

from app.core.kv import InMemoryKeyValueStore
from app.core.rate_limit import InMemoryRateLimiter


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def run(coro):
    return asyncio.run(coro)


def test_allows_up_to_limit_then_blocks_with_retry_after():
    clock = Clock()
    limiter = InMemoryRateLimiter(clock)

    async def go():
        results = [await limiter.hit("login:1.2.3.4", 3, 60) for _ in range(4)]
        return results

    results = run(go())
    assert [r.allowed for r in results] == [True, True, True, False]
    assert results[0].remaining == 2
    assert results[3].retry_after_seconds == 60


def test_window_slides_and_allows_again():
    clock = Clock()
    limiter = InMemoryRateLimiter(clock)

    async def go():
        for _ in range(3):
            await limiter.hit("k", 3, 60)
        blocked = await limiter.hit("k", 3, 60)
        clock.now += 61
        allowed = await limiter.hit("k", 3, 60)
        return blocked, allowed

    blocked, allowed = run(go())
    assert not blocked.allowed
    assert allowed.allowed


def test_keys_are_independent():
    limiter = InMemoryRateLimiter(Clock())

    async def go():
        await limiter.hit("a", 1, 60)
        return await limiter.hit("a", 1, 60), await limiter.hit("b", 1, 60)

    a, b = run(go())
    assert not a.allowed
    assert b.allowed


def test_reset_clears_counter():
    limiter = InMemoryRateLimiter(Clock())

    async def go():
        await limiter.hit("a", 1, 60)
        await limiter.reset("a")
        return await limiter.hit("a", 1, 60)

    assert run(go()).allowed


def test_kv_pop_is_single_use():
    store = InMemoryKeyValueStore(Clock())

    async def go():
        await store.set("state", "verifier", 600)
        return await store.pop("state"), await store.pop("state")

    first, second = run(go())
    assert first == "verifier"
    assert second is None


def test_kv_expires():
    clock = Clock()
    store = InMemoryKeyValueStore(clock)

    async def go():
        await store.set("state", "v", 10)
        clock.now += 11
        return await store.pop("state")

    assert run(go()) is None
