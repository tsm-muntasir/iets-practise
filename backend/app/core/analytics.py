"""Progress arithmetic. Pure Python: facts in, numbers out, no clock and no database.

Two rules shape everything here.

1. Estimated and measured values are kept apart. A band is an AI-generated estimate. Minutes spoken, sessions,
   practice days, words per minute and counts are measured. They are never mixed in one number.
2. A trend is only drawn across scores that were made the same way. Every score carries the rubric version and
   the scoring method that produced it. When either changes, the series is cut, and nothing is said about
   the change between the two sides. A new method moving every score by half a band is not progress.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

CRITERIA = ("fluency_coherence", "lexical_resource", "grammar_range_accuracy")


@dataclass(frozen=True)
class ScorePoint:
    """One evaluation. `bands` holds only the criteria that were assessed."""

    id: str
    at: datetime
    day: date
    overall: float | None
    bands: dict[str, float]
    rubric_version: str
    scoring_method: str

    @property
    def method_key(self) -> tuple[str, str]:
        return (self.rubric_version, self.scoring_method)


@dataclass(frozen=True)
class Segment:
    rubric_version: str
    scoring_method: str
    points: tuple[ScorePoint, ...]


def segments(points: Sequence[ScorePoint]) -> list[Segment]:
    """Cut the scores, oldest first, wherever the rubric or the scoring method changes."""
    out: list[Segment] = []
    current: list[ScorePoint] = []
    for p in sorted(points, key=lambda p: p.at):
        if current and p.method_key != current[-1].method_key:
            out.append(Segment(*current[-1].method_key, tuple(current)))
            current = []
        current.append(p)
    if current:
        out.append(Segment(*current[-1].method_key, tuple(current)))
    return out


@dataclass(frozen=True)
class Comparison:
    comparable: bool
    reason: str | None
    overall_change: float | None
    changes: dict[str, float]


def compare(older: ScorePoint, newer: ScorePoint) -> Comparison:
    """How the newer attempt differs from the older, but only if both were scored the same way."""
    if older.method_key != newer.method_key:
        return Comparison(
            False,
            "These two were scored by different versions of the scoring method, so their bands cannot be "
            "compared. A difference could come from the method and not from you.",
            None,
            {},
        )
    changes = {
        c: round(newer.bands[c] - older.bands[c], 1)
        for c in CRITERIA
        if c in newer.bands and c in older.bands
    }
    overall = (
        round(newer.overall - older.overall, 1)
        if newer.overall is not None and older.overall is not None
        else None
    )
    return Comparison(True, None, overall, changes)


def progress_to_target(first: float | None, latest: float | None, target: float | None) -> float | None:
    """Share of the way from the first to the target band, between 0 and 1. None when it cannot be said.

    The first and latest must come from the same segment (the caller passes the latest segment only).
    """
    if first is None or latest is None or target is None or target <= first:
        return None
    return max(0.0, min(1.0, (latest - first) / (target - first)))


def week_starts(today: date, weeks: int) -> list[date]:
    """Mondays of the last `weeks` weeks, oldest first, ending with the week containing `today`."""
    this_week = today - timedelta(days=today.weekday())
    return [this_week - timedelta(weeks=n) for n in range(weeks - 1, -1, -1)]


def sum_by_week(items: Sequence[tuple[date, float]], starts: Sequence[date]) -> list[float]:
    """Add up values by week. A week with nothing is 0, which is true for counts and minutes."""
    totals = {s: 0.0 for s in starts}
    for day, value in items:
        monday = day - timedelta(days=day.weekday())
        if monday in totals:
            totals[monday] += value
    return [round(totals[s], 2) for s in starts]


def month_bounds(year: int, month: int) -> tuple[date, date]:
    """First and last day of a month."""
    first = date(year, month, 1)
    nxt = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return first, nxt - timedelta(days=1)


@dataclass(frozen=True)
class Totals:
    """Measured totals for a period. Every field is a count or a duration, never an estimate."""

    practice_days: int
    speaking_minutes: float
    sessions: int
    mock_tests: int
    tutor_conversations: int
    words_added: int
    word_reviews: int
    mistakes: int


def delta(current: float, previous: float) -> float:
    return round(current - previous, 2)


def totals_delta(current: Totals, previous: Totals) -> dict[str, float]:
    return {
        "practice_days": delta(current.practice_days, previous.practice_days),
        "speaking_minutes": delta(current.speaking_minutes, previous.speaking_minutes),
        "sessions": delta(current.sessions, previous.sessions),
        "words_added": delta(current.words_added, previous.words_added),
        "word_reviews": delta(current.word_reviews, previous.word_reviews),
        "mistakes": delta(current.mistakes, previous.mistakes),
    }


def window_start(today: date, history_days: int | None) -> date | None:
    """The first day the learner's plan lets them see, or None for no limit."""
    return None if history_days is None else today - timedelta(days=history_days - 1)


def within_window(day: date, start: date | None) -> bool:
    return start is None or day >= start
