"""Spaced repetition scheduling (the SM-2 algorithm). Pure Python, deterministic, no clock of its own.

SM-2 (Wozniak, 1990) after each review with a quality from 0 (blackout) to 5 (perfect):
  - quality below 3: the card starts again. Repetitions go to 0 and it is due the next day. The ease
    factor is left as it was.
  - quality 3 or more: the first success is due in 1 day, the second in 6, and after that the previous
    interval times the ease factor, taken after this answer has updated it. The ease factor moves by
    0.1 - (5 - q) * (0.08 + (5 - q) * 0.02), and never drops below 1.3.

A card counts as learned once its interval reaches 21 days (a common threshold for a "mature" card). That
number is a convention of this product, not part of SM-2.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

MIN_EASE = 1.3
INITIAL_EASE = 2.5
LEARNED_AFTER_DAYS = 21
PASS_QUALITY = 3


@dataclass(frozen=True)
class CardState:
    ease: float = INITIAL_EASE
    interval_days: int = 0
    repetitions: int = 0
    lapses: int = 0


def next_state(state: CardState, quality: int) -> CardState:
    if not 0 <= quality <= 5:
        raise ValueError("quality must be between 0 and 5")
    if quality < PASS_QUALITY:
        return CardState(state.ease, 1, 0, state.lapses + 1)
    ease = state.ease + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    ease = round(max(MIN_EASE, ease), 2)
    repetitions = state.repetitions + 1
    if repetitions == 1:
        interval = 1
    elif repetitions == 2:
        interval = 6
    else:
        interval = max(1, round(state.interval_days * ease))
    return CardState(ease, interval, repetitions, state.lapses)


def due_at(reviewed_at: datetime, state: CardState) -> datetime:
    return reviewed_at + timedelta(days=state.interval_days)


def is_learned(state: CardState) -> bool:
    return state.interval_days >= LEARNED_AFTER_DAYS


def status_for(state: CardState) -> str:
    if state.repetitions == 0 and state.interval_days == 0:
        return "new"
    return "learned" if is_learned(state) else "learning"
