"""LLM provider interface and the types shared by every implementation.

Application code depends on these types only. Vendor details live in app/ai/providers/. A provider
turns one `LLMRequest` into one `RawCompletion` (text plus usage). Parsing, schema validation and
the repair retry are the same for every vendor, so they live in app/ai/structured.py.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Generic, Literal, Protocol, TypeVar

ModelTier = Literal["fast", "quality"]
T = TypeVar("T")


@dataclass(frozen=True)
class ChatMessage:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class Usage:
    """Units the vendor bills on. Cost is derived later from configured prices, never stored here."""

    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens)


@dataclass(frozen=True)
class LLMRequest:
    system: str
    messages: Sequence[ChatMessage]
    # Structure-only JSON Schema sent to the vendor. Value constraints are enforced by Pydantic afterwards.
    json_schema: dict[str, Any]
    schema_name: str
    tier: ModelTier
    max_tokens: int
    # Canned reply used only by the labelled development provider. Real providers ignore it.
    dev_example: str | None = None


@dataclass(frozen=True)
class RawCompletion:
    text: str
    usage: Usage
    provider: str
    model: str
    latency_ms: int
    finish_reason: str | None = None


class LLMProvider(Protocol):
    name: str

    async def generate(self, request: LLMRequest) -> RawCompletion: ...


@dataclass(frozen=True)
class StructuredResult(Generic[T]):
    value: T
    usage: Usage
    provider: str
    model: str
    latency_ms: int
    attempts: int
    repaired: bool
    is_dev_fallback: bool = False
    warnings: tuple[str, ...] = field(default_factory=tuple)
