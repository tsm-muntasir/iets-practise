"""Speech prices and the arithmetic that turns audio seconds or characters into a cost.

Prices are never built in. An admin copies them from the vendor's price list (system_settings key
`speech_pricing`). Without a matching price a call's cost stays unknown, and unknown is never counted as zero.

  stt: USD per audio minute          cost = seconds / 60 * price
  tts: USD per million characters    cost = characters / 1,000,000 * price
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

SPEECH_PRICING_KEY = "speech_pricing"
CAPABILITIES = ("stt", "tts")


class SpeechPricingError(ValueError):
    pass


@dataclass(frozen=True)
class SpeechPrice:
    provider: str
    capability: str
    usd_per_unit: Decimal
    effective_from: date


def parse_speech_prices(entries: Sequence[dict[str, Any]]) -> list[SpeechPrice]:
    parsed: list[SpeechPrice] = []
    seen: set[tuple[str, str, date]] = set()
    for raw in entries:
        provider = str(raw.get("provider", "")).strip().lower()
        capability = str(raw.get("capability", ""))
        if not provider or capability not in CAPABILITIES:
            raise SpeechPricingError("Each price needs a provider and a capability of stt or tts.")
        try:
            price = Decimal(str(raw.get("usd_per_unit")))
            effective = date.fromisoformat(str(raw.get("effective_from")))
        except (InvalidOperation, ValueError) as exc:
            raise SpeechPricingError("A price or date could not be read.") from exc
        if not price.is_finite() or price < 0:
            raise SpeechPricingError("A price cannot be negative.")
        key = (provider, capability, effective)
        if key in seen:
            raise SpeechPricingError("Two prices have the same provider, capability and start date.")
        seen.add(key)
        parsed.append(SpeechPrice(provider, capability, price, effective))
    return sorted(parsed, key=lambda p: (p.provider, p.capability, p.effective_from))


def price_on(prices: Sequence[SpeechPrice], provider: str, capability: str, day: date) -> SpeechPrice | None:
    """The price in force on `day`: the latest one that started on or before it."""
    best: SpeechPrice | None = None
    for p in prices:
        if p.provider == provider.lower() and p.capability == capability and p.effective_from <= day:
            if best is None or p.effective_from > best.effective_from:
                best = p
    return best


def speech_cost_micro_usd(
    capability: str, *, audio_seconds: int, characters: int, usd_per_unit: Decimal
) -> int:
    if capability == "stt":
        usd = Decimal(audio_seconds) / Decimal(60) * usd_per_unit
    else:
        usd = Decimal(characters) / Decimal(1_000_000) * usd_per_unit
    return int((usd * Decimal(1_000_000)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
