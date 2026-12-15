"""Cost estimation from a configurable price table. Standard library only.

The repository ships with no prices, because vendor prices change and I have not verified current
ones. With no matching entry, cost is None ("unknown"), never 0. Prices are USD per one million tokens.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any


@dataclass(frozen=True)
class PriceEntry:
    provider: str
    model: str
    input_per_million_usd: Decimal
    output_per_million_usd: Decimal
    effective_from: date


class PricingError(ValueError):
    pass


def parse_entries(raw: Iterable[Mapping[str, Any]]) -> list[PriceEntry]:
    """Validate the stored price table. Raises PricingError with a readable reason."""
    entries: list[PriceEntry] = []
    for i, item in enumerate(raw):
        where = f"entry {i + 1}"
        provider, model = str(item.get("provider", "")).strip().lower(), str(item.get("model", "")).strip()
        if not provider or not model:
            raise PricingError(f"{where}: provider and model are required")
        try:
            inp = Decimal(str(item["input_per_million_usd"]))
            out = Decimal(str(item["output_per_million_usd"]))
        except (KeyError, InvalidOperation):
            raise PricingError(
                f"{where}: input_per_million_usd and output_per_million_usd must be numbers"
            ) from None
        if not (inp.is_finite() and out.is_finite()) or inp < 0 or out < 0:
            raise PricingError(f"{where}: prices cannot be negative")
        try:
            effective = date.fromisoformat(str(item["effective_from"]))
        except (KeyError, ValueError):
            raise PricingError(f"{where}: effective_from must be a date like 2026-12-15") from None
        entries.append(PriceEntry(provider, model, inp, out, effective))
    return entries


def find_price(entries: Iterable[PriceEntry], provider: str, model: str, at: datetime) -> PriceEntry | None:
    """The newest entry for this provider and model that is already in effect."""
    candidates = [
        e
        for e in entries
        if e.provider == provider.lower() and e.model == model and e.effective_from <= at.date()
    ]
    return max(candidates, key=lambda e: e.effective_from, default=None)


def cost_micro_usd(entry: PriceEntry | None, input_tokens: int, output_tokens: int) -> int | None:
    """Cost in millionths of a dollar. USD per million tokens times tokens is exactly micro-USD."""
    if entry is None:
        return None
    total = (
        Decimal(input_tokens) * entry.input_per_million_usd
        + Decimal(output_tokens) * entry.output_per_million_usd
    )
    return int(total.to_integral_value(rounding="ROUND_HALF_UP"))
