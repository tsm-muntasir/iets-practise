"""The cost model report: what each feature costs to run, from what was actually logged.

Language-model cost comes from the price table at the time of each call (ai_usage_logs.cost_micro_usd).
Speech cost is worked out here from logged audio seconds or characters and the speech price in force on the
day of the call. Anything without a price is counted as unknown and left out of the totals.
See docs/PAYMENTS.md.
"""

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.costs import (
    SPEECH_PRICING_KEY,
    SpeechPrice,
    parse_speech_prices,
    price_on,
    speech_cost_micro_usd,
)
from app.models.ai_ops import AiUsageLog
from app.models.practice import IeltsMockTest
from app.repositories.settings import SettingsRepository

MOCK_TEST_FEATURES = ("ielts_transcribe", "ielts_evaluation")

NOTES = (
    "Cost is built only from prices an admin has entered. A call without a price is unknown, never zero, "
    "and is left out of every total here.",
    "Speech cost is an estimate from logged seconds or characters and the price in force on the day.",
    "Failed calls are included in call counts. Their cost is included when the vendor reported usage.",
)


async def load_speech_prices(db: AsyncSession) -> list[SpeechPrice]:
    stored = await SettingsRepository(db).get(SPEECH_PRICING_KEY)
    return parse_speech_prices((stored or {}).get("entries", []))


def _blank() -> dict[str, Any]:
    return {
        "calls": 0,
        "ok_calls": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "audio_seconds": 0,
        "characters": 0,
        "known_cost_micro_usd": 0,
        "speech_estimated_cost_micro_usd": 0,
        "calls_with_unknown_cost": 0,
    }


def _add(into: dict[str, Any], row: dict[str, Any]) -> None:
    for key, value in row.items():
        into[key] += value


async def cost_report(db: AsyncSession, days: int, now: datetime) -> dict[str, Any]:
    since = now - timedelta(days=days)
    ok = AiUsageLog.status == "ok"
    unpriced = ok & AiUsageLog.cost_micro_usd.is_(None)
    day = cast(AiUsageLog.created_at, Date).label("day")
    rows = (
        await db.execute(
            select(
                AiUsageLog.feature,
                AiUsageLog.capability,
                AiUsageLog.provider,
                day,
                func.count().label("calls"),
                func.count().filter(ok).label("ok_calls"),
                func.coalesce(func.sum(AiUsageLog.input_tokens), 0).label("input_tokens"),
                func.coalesce(func.sum(AiUsageLog.output_tokens), 0).label("output_tokens"),
                func.coalesce(func.sum(AiUsageLog.audio_seconds).filter(ok), 0).label("audio_seconds"),
                func.coalesce(func.sum(AiUsageLog.characters).filter(ok), 0).label("characters"),
                func.coalesce(func.sum(AiUsageLog.cost_micro_usd), 0).label("known_cost_micro_usd"),
                func.count().filter(unpriced).label("unknown_calls"),
                # What a speech price could cover: successful calls with a measured size and no cost yet.
                func.count()
                .filter(
                    unpriced & (AiUsageLog.audio_seconds.is_not(None) | AiUsageLog.characters.is_not(None))
                )
                .label("priceable_calls"),
                func.coalesce(func.sum(AiUsageLog.audio_seconds).filter(unpriced), 0).label(
                    "unpriced_seconds"
                ),
                func.coalesce(func.sum(AiUsageLog.characters).filter(unpriced), 0).label(
                    "unpriced_characters"
                ),
            )
            .where(AiUsageLog.created_at >= since)
            .group_by(AiUsageLog.feature, AiUsageLog.capability, AiUsageLog.provider, day)
        )
    ).all()

    prices = await load_speech_prices(db)
    by_feature: dict[tuple[str, str], dict[str, Any]] = defaultdict(_blank)
    for r in rows:
        m = r._mapping
        speech_micro, unknown = 0, int(m["unknown_calls"])
        if m["capability"] in ("stt", "tts"):
            price = price_on(prices, m["provider"], m["capability"], m["day"])
            if price is not None:
                speech_micro = speech_cost_micro_usd(
                    m["capability"],
                    audio_seconds=int(m["unpriced_seconds"]),
                    characters=int(m["unpriced_characters"]),
                    usd_per_unit=price.usd_per_unit,
                )
                unknown -= int(m["priceable_calls"])
        _add(
            by_feature[(m["feature"], m["capability"])],
            {
                "calls": int(m["calls"]),
                "ok_calls": int(m["ok_calls"]),
                "input_tokens": int(m["input_tokens"]),
                "output_tokens": int(m["output_tokens"]),
                "audio_seconds": int(m["audio_seconds"]),
                "characters": int(m["characters"]),
                "known_cost_micro_usd": int(m["known_cost_micro_usd"]),
                "speech_estimated_cost_micro_usd": speech_micro,
                "calls_with_unknown_cost": unknown,
            },
        )

    features = [
        {"feature": f, "capability": c, **v} for (f, c), v in sorted(by_feature.items(), key=lambda kv: kv[0])
    ]
    totals = _blank()
    for f in features:
        _add(totals, {k: f[k] for k in totals})

    tests = (
        await db.execute(
            select(func.count())
            .select_from(IeltsMockTest)
            .where(IeltsMockTest.report_status == "ready", IeltsMockTest.report_updated_at >= since)
        )
    ).scalar_one()
    mock = _blank()
    for f in features:
        if f["feature"] in MOCK_TEST_FEATURES:
            _add(mock, {k: f[k] for k in mock})
    cost = mock["known_cost_micro_usd"] + mock["speech_estimated_cost_micro_usd"]
    complete = bool(tests) and mock["calls_with_unknown_cost"] == 0
    return {
        "days": days,
        "since": since.date().isoformat(),
        "notes": list(NOTES),
        "speech_pricing_configured": bool(prices),
        "totals": totals,
        "by_feature": features,
        "mock_test": {
            "reports_ready": int(tests),
            "features": list(MOCK_TEST_FEATURES),
            "cost_micro_usd": cost,
            "calls_with_unknown_cost": mock["calls_with_unknown_cost"],
            # An average is only worth quoting when no call in it is missing a price.
            "average_cost_micro_usd": round(cost / tests) if complete else None,
            "average_is_complete": complete,
        },
    }
