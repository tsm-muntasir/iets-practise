"""Speech price parsing and arithmetic. Prices here are test numbers, not anyone's real price."""

from datetime import date
from decimal import Decimal

import pytest

from app.core.costs import SpeechPricingError, parse_speech_prices, price_on, speech_cost_micro_usd


def entry(**over):
    return {
        "provider": "deepgram",
        "capability": "stt",
        "usd_per_unit": "0.5",
        "effective_from": "2026-01-01",
        **over,
    }


def test_stt_is_priced_per_audio_minute():
    # 90 seconds at $0.50 per minute is $0.75, which is 750,000 micro-dollars.
    assert (
        speech_cost_micro_usd("stt", audio_seconds=90, characters=0, usd_per_unit=Decimal("0.5")) == 750_000
    )


def test_tts_is_priced_per_million_characters():
    # 2,000 characters at $10 per million is $0.02.
    assert (
        speech_cost_micro_usd("tts", audio_seconds=0, characters=2000, usd_per_unit=Decimal("10")) == 20_000
    )


def test_a_price_of_zero_gives_zero_and_is_a_real_price_not_unknown():
    assert speech_cost_micro_usd("stt", audio_seconds=60, characters=0, usd_per_unit=Decimal("0")) == 0


def test_the_price_in_force_on_a_day_is_the_latest_one_that_had_started():
    prices = parse_speech_prices([entry(), entry(usd_per_unit="1", effective_from="2026-03-01")])
    assert price_on(prices, "deepgram", "stt", date(2025, 12, 31)) is None
    assert price_on(prices, "deepgram", "stt", date(2026, 2, 28)).usd_per_unit == Decimal("0.5")
    assert price_on(prices, "deepgram", "stt", date(2026, 3, 1)).usd_per_unit == Decimal("1")


def test_a_price_is_for_one_provider_and_one_capability():
    prices = parse_speech_prices([entry()])
    assert price_on(prices, "other", "stt", date(2026, 6, 1)) is None
    assert price_on(prices, "deepgram", "tts", date(2026, 6, 1)) is None
    assert price_on(prices, "Deepgram", "stt", date(2026, 6, 1)) is not None


@pytest.mark.parametrize(
    "bad",
    [
        entry(provider=""),
        entry(capability="llm"),
        entry(usd_per_unit="abc"),
        entry(usd_per_unit="-1"),
        entry(usd_per_unit="NaN"),
        entry(effective_from="soon"),
    ],
)
def test_bad_prices_are_refused(bad):
    with pytest.raises(SpeechPricingError):
        parse_speech_prices([bad])


def test_two_prices_for_the_same_start_date_are_refused():
    with pytest.raises(SpeechPricingError):
        parse_speech_prices([entry(), entry(usd_per_unit="2")])


def test_no_entries_means_no_prices():
    assert parse_speech_prices([]) == []
