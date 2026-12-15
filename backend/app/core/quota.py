"""Quota periods and allowance arithmetic. Standard library only.

Periods use UTC boundaries (not the learner's timezone) so changing a timezone setting
cannot reset an allowance. See docs/QUOTAS.md section 3.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum


class Feature(StrEnum):
    SPEAKING_SECONDS = "speaking_seconds"
    MOCK_TESTS = "mock_tests"
    AI_TEXT_REQUESTS = "ai_text_requests"


def _utc(now: datetime) -> datetime:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    return now.astimezone(UTC)


def daily_period_key(now: datetime) -> str:
    return f"d:{_utc(now).date().isoformat()}"


def daily_resets_at(now: datetime) -> datetime:
    day = _utc(now).date()
    return datetime(day.year, day.month, day.day, tzinfo=UTC) + timedelta(days=1)


def calendar_month_period_key(now: datetime) -> str:
    n = _utc(now)
    return f"m:{n.year:04d}-{n.month:02d}"


def calendar_month_resets_at(now: datetime) -> datetime:
    n = _utc(now)
    year, month = (n.year + 1, 1) if n.month == 12 else (n.year, n.month + 1)
    return datetime(year, month, 1, tzinfo=UTC)


def billing_period_key(subscription_id: str, period_start: date) -> str:
    return f"p:{subscription_id}:{period_start.isoformat()}"


@dataclass(frozen=True)
class Allowance:
    feature: str
    limit: int
    used: int
    period_key: str
    resets_at: datetime

    @property
    def remaining(self) -> int:
        return max(self.limit - self.used, 0)

    @property
    def fraction_used(self) -> float:
        if self.limit <= 0:
            return 1.0
        return min(self.used / self.limit, 1.0)

    @property
    def warning(self) -> str | None:
        if self.fraction_used >= 1.0:
            return "exhausted"
        if self.fraction_used >= 0.8:
            return "near_limit"
        return None


def round_up_seconds(duration_ms: int) -> int:
    """Audio is billed in whole seconds, rounded up. Zero or negative durations bill zero."""
    if duration_ms <= 0:
        return 0
    return -(-duration_ms // 1000)


def minutes_to_seconds(minutes: int) -> int:
    return minutes * 60
