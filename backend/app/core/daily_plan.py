"""What to practise today. Pure Python: facts in, a short list of tasks out.

Nothing here is guessed about the learner. Every task comes from something that is true now (cards due,
a repeated grammar pattern, how long since a mock test), and says so. The minutes are my estimates and are
shown as estimates.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

DEFAULT_MINUTES = 10
TASK_PATHS = {
    "vocabulary_review": "/app/vocabulary",
    "grammar_practice": "/app/grammar",
    "tutor": "/app/tutor",
    "mock_test": "/app/ielts",
}
# One suggestion per weekday, so the tutor topic changes from day to day.
TUTOR_MODES = ("casual", "daily", "storytelling", "travel", "debate", "business", "academic")
MOCK_EVERY_DAYS = 7
MOCK_MIN_BUDGET = 30
CARDS_PER_SESSION = 20


@dataclass(frozen=True)
class Facts:
    due_cards: int
    weak_category: str | None
    weak_label: str | None
    weak_count: int
    daily_minutes: int | None
    weekday: int  # 0 = Monday
    mock_allowed: bool
    days_since_mock: int | None
    done_today: frozenset[str]  # kinds of task finished today


@dataclass(frozen=True)
class Task:
    kind: str
    title: str
    reason: str
    minutes: int
    path: str
    done: bool
    suggested_mode: str | None = None


def plan_day(facts: Facts) -> list[Task]:
    budget = facts.daily_minutes or DEFAULT_MINUTES
    candidates: list[Task] = []

    if facts.due_cards > 0:
        n = min(facts.due_cards, CARDS_PER_SESSION)
        candidates.append(
            Task(
                "vocabulary_review",
                "Review your words",
                f"{facts.due_cards} {'word is' if facts.due_cards == 1 else 'words are'} due for review.",
                max(2, min(10, math.ceil(n * 0.5))),
                TASK_PATHS["vocabulary_review"],
                "vocabulary_review" in facts.done_today,
            )
        )
    if facts.weak_category and facts.weak_label:
        candidates.append(
            Task(
                "grammar_practice",
                f"Practise: {facts.weak_label.lower()}",
                f"You have made this kind of mistake {facts.weak_count} times.",
                5,
                TASK_PATHS["grammar_practice"],
                "grammar_practice" in facts.done_today,
            )
        )
    mode = TUTOR_MODES[facts.weekday % len(TUTOR_MODES)]
    candidates.append(
        Task(
            "tutor",
            "Talk with the tutor",
            "Speaking is the fastest way to improve it.",
            10,
            TASK_PATHS["tutor"],
            "tutor" in facts.done_today,
            suggested_mode=mode,
        )
    )
    if (
        facts.mock_allowed
        and budget >= MOCK_MIN_BUDGET
        and (facts.days_since_mock is None or facts.days_since_mock >= MOCK_EVERY_DAYS)
    ):
        since = (
            "You have not taken one yet."
            if facts.days_since_mock is None
            else f"Your last one was {facts.days_since_mock} days ago."
        )
        candidates.append(
            Task(
                "mock_test",
                "Take a mock test",
                since,
                15,
                TASK_PATHS["mock_test"],
                "mock_test" in facts.done_today,
            )
        )

    chosen: list[Task] = []
    spent = 0
    for task in candidates:
        if task.done:
            chosen.append(task)  # already finished today, so it does not use up the time
            continue
        if spent + task.minutes <= budget or not [t for t in chosen if not t.done]:
            chosen.append(task)
            spent += task.minutes
    return chosen


def todays_minutes(tasks: Sequence[Task]) -> int:
    return sum(t.minutes for t in tasks if not t.done)
