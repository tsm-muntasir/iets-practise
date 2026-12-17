"""Practice days and streaks, counted in the learner's own time zone. Pure Python.

A day belongs to the learner's local calendar, so practising at 23:30 in Dhaka counts for that evening
and not for the next UTC day. A streak is not broken until a whole local day passes with no practice,
so a learner who practised yesterday and has not yet practised today still has a streak.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TIMEZONE = "UTC"


def zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or DEFAULT_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        return ZoneInfo(DEFAULT_TIMEZONE)


def local_day(moment: datetime, tz_name: str | None) -> date:
    """The learner's calendar date at `moment` (which must be timezone-aware)."""
    if moment.tzinfo is None:
        raise ValueError("moment must be timezone-aware")
    return moment.astimezone(zone(tz_name)).date()


def week_start(day: date) -> date:
    """Monday of the week containing `day`."""
    return day - timedelta(days=day.weekday())


@dataclass(frozen=True)
class StreakStats:
    current: int
    longest: int
    active_today: bool
    days_this_week: int


def streak_stats(days: set[date], today: date) -> StreakStats:
    active_today = today in days
    cursor = today if active_today else today - timedelta(days=1)
    current = 0
    while cursor in days:
        current += 1
        cursor -= timedelta(days=1)

    longest = run = 0
    previous: date | None = None
    for day in sorted(days):
        run = run + 1 if previous is not None and day - previous == timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day

    start = week_start(today)
    in_week = sum(1 for d in days if start <= d <= today)
    return StreakStats(current, longest, active_today, in_week)
