"""LLM provider interface and result types.

Application services depend on these Protocols only. Vendor SDKs are imported only inside
provider implementations (added in Phase 3), so providers stay replaceable.
"""

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from typing import Generic, Literal, Protocol, TypeVar

from pydantic import BaseModel

ModelTier = Literal["fast", "quality"]
T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class Usage:
    """Billing units reported by the vendor. Cost is derived later from configured prices."""

    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class LLMResult(Generic[T]):
    value: T
    usage: Usage
    provider: str
    model: str
    latency_ms: int


class LLMProvider(Protocol):
    name: str

    async def complete_json(
        self,
        *,
        system: str,
        messages: Sequence[ChatMessage],
        schema: type[T],
        tier: ModelTier,
        max_tokens: int,
    ) -> LLMResult[T]:
        """Return output validated against `schema`. Raise AIOutputInvalid after one repair retry."""
        ...

    def stream_text(
        self, *, system: str, messages: Sequence[ChatMessage], tier: ModelTier, max_tokens: int
    ) -> AsyncIterator[str]: ...
