"""Grammar mistake categories and pattern detection. Pure Python.

A mistake is a pattern when the same kind keeps coming back. The count of mistakes by category, how recent
they are and a few of the learner's own sentences are all the coach needs to say where to practise.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

CATEGORIES = (
    "subject_verb_agreement",
    "tense",
    "article",
    "preposition",
    "sentence_structure",
    "word_order",
    "verb_form",
    "complex_sentence",
    "other",
)
CATEGORY_LABELS = {
    "subject_verb_agreement": "Subject and verb agreement",
    "tense": "Verb tenses",
    "article": "Articles (a, an, the)",
    "preposition": "Prepositions",
    "sentence_structure": "Sentence structure",
    "word_order": "Word order",
    "verb_form": "Verb forms",
    "complex_sentence": "Complex sentences",
    "other": "Other mistakes",
}
REPEAT_AT = 2  # the same category this many times is called a repeated pattern
MAX_EXAMPLES = 3


def normalise_category(raw: str | None) -> str:
    key = (raw or "").strip().lower().replace(" ", "_").replace("-", "_")
    return key if key in CATEGORIES else "other"


def sentence_key(text: str) -> str:
    """Lower-case words only, so the same mistake saved twice is stored once."""
    return " ".join("".join(c if c.isalnum() or c == "'" else " " for c in text.lower()).split())


@dataclass(frozen=True)
class Mistake:
    category: str
    said: str
    better: str
    explanation: str
    seen_at: datetime


@dataclass(frozen=True)
class Pattern:
    category: str
    label: str
    count: int
    last_seen: datetime
    repeated: bool
    examples: tuple[Mistake, ...]


def summarise(mistakes: Sequence[Mistake]) -> list[Pattern]:
    """Patterns, most frequent first, then most recent."""
    groups: dict[str, list[Mistake]] = defaultdict(list)
    for m in mistakes:
        groups[m.category].append(m)
    patterns = []
    for category, items in groups.items():
        newest_first = sorted(items, key=lambda m: m.seen_at, reverse=True)
        patterns.append(
            Pattern(
                category=category,
                label=CATEGORY_LABELS.get(category, CATEGORY_LABELS["other"]),
                count=len(items),
                last_seen=newest_first[0].seen_at,
                repeated=len(items) >= REPEAT_AT,
                examples=tuple(newest_first[:MAX_EXAMPLES]),
            )
        )
    return sorted(patterns, key=lambda p: (-p.count, -p.last_seen.timestamp(), p.category))


def weakest(patterns: Sequence[Pattern]) -> Pattern | None:
    """Where to practise first: the biggest *repeated* pattern, ignoring the catch-all category."""
    named = [p for p in patterns if p.category != "other" and p.repeated]
    return named[0] if named else None
