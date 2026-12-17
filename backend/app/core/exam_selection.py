"""Choosing which questions a mock test asks. Pure Python: the random source is passed in.

Rules: prefer questions and cue cards the learner has not met, keep Part 1 questions grouped by topic
like a real interview, and never ask the same question twice in one test.
"""

import random
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class QuestionRef:
    id: str
    topic: str
    text: str


@dataclass(frozen=True)
class CardRef:
    id: str
    topic: str


class NotEnoughContent(ValueError):
    """The published question bank is too small for the test shape."""


def pick_part1(
    candidates: Sequence[QuestionRef],
    seen: set[str],
    count: int,
    rng: random.Random,
    *,
    topics_per_test: int = 3,
) -> list[QuestionRef]:
    unique = {q.id: q for q in candidates}
    if len(unique) < count:
        raise NotEnoughContent(f"Need {count} Part 1 questions, only {len(unique)} are published.")
    by_topic: dict[str, list[QuestionRef]] = defaultdict(list)
    for q in unique.values():
        by_topic[q.topic].append(q)

    topics = sorted(by_topic)  # sorted first, so the shuffle is the only source of variation
    rng.shuffle(topics)
    # Topics with the most unseen questions first. The sort is stable, so ties stay shuffled.
    topics.sort(key=lambda t: -sum(1 for q in by_topic[t] if q.id not in seen))
    chosen = topics[: max(1, topics_per_test)]

    # Spread the count across the chosen topics, then top up from any topic if one is short.
    share = [count // len(chosen) + (1 if i < count % len(chosen) else 0) for i in range(len(chosen))]
    picked: list[QuestionRef] = []
    used: set[str] = set()
    for topic, n in zip(chosen, share, strict=True):
        pool = sorted(by_topic[topic], key=lambda q: q.id)
        rng.shuffle(pool)
        pool.sort(key=lambda q: q.id in seen)  # unseen first, stable
        for q in pool[:n]:
            picked.append(q)
            used.add(q.id)
    if len(picked) < count:
        rest = sorted((q for q in unique.values() if q.id not in used), key=lambda q: q.id)
        rng.shuffle(rest)
        rest.sort(key=lambda q: q.id in seen)
        picked.extend(rest[: count - len(picked)])
    return picked


def pick_cue_card(cards: Sequence[CardRef], history: Sequence[str], rng: random.Random) -> CardRef:
    """`history` is the learner's earlier cue card ids, oldest first. Unseen wins, then the least recent."""
    if not cards:
        raise NotEnoughContent("No cue cards are published.")
    ordered = sorted(cards, key=lambda c: c.id)
    seen = set(history)
    unseen = [c for c in ordered if c.id not in seen]
    if unseen:
        return rng.choice(unseen)
    last_use = {card_id: i for i, card_id in enumerate(history)}  # later index = more recent
    oldest = min(last_use[c.id] for c in ordered)
    return rng.choice([c for c in ordered if last_use[c.id] == oldest])
