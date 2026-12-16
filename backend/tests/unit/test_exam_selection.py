import random

import pytest

from app.core.exam_selection import CardRef, NotEnoughContent, QuestionRef, pick_cue_card, pick_part1


def bank(topics: int = 6, per: int = 5) -> list[QuestionRef]:
    return [
        QuestionRef(f"q{t}-{i}", f"topic{t}", f"Question {t}-{i}?") for t in range(topics) for i in range(per)
    ]


def test_part1_returns_the_requested_count_with_no_duplicates():
    picked = pick_part1(bank(), set(), 8, random.Random(1))
    assert len(picked) == 8 and len({q.id for q in picked}) == 8


def test_part1_uses_three_topics_and_keeps_each_topic_together():
    picked = pick_part1(bank(), set(), 8, random.Random(2))
    topics = [q.topic for q in picked]
    assert len(set(topics)) == 3
    # grouped: a topic never reappears after another topic started
    collapsed = [t for i, t in enumerate(topics) if i == 0 or topics[i - 1] != t]
    assert len(collapsed) == 3


def test_part1_prefers_questions_the_learner_has_not_seen():
    questions = bank()
    seen = {q.id for q in questions if q.topic in ("topic0", "topic1", "topic2")}
    picked = pick_part1(questions, seen, 8, random.Random(3))
    assert all(q.id not in seen for q in picked)


def test_part1_falls_back_to_seen_questions_when_the_bank_is_mostly_used():
    questions = bank(topics=3, per=4)  # 12 questions
    seen = {q.id for q in questions}
    picked = pick_part1(questions, seen, 8, random.Random(4))
    assert len(picked) == 8 and len({q.id for q in picked}) == 8


def test_part1_tops_up_from_other_topics_when_chosen_topics_are_short():
    questions = (
        [QuestionRef(f"a{i}", "a", "x") for i in range(1)]
        + [QuestionRef(f"b{i}", "b", "x") for i in range(1)]
        + [QuestionRef(f"c{i}", "c", "x") for i in range(1)]
        + [QuestionRef(f"d{i}", "d", "x") for i in range(9)]
    )
    picked = pick_part1(questions, set(), 8, random.Random(5))
    assert len(picked) == 8 and len({q.id for q in picked}) == 8


def test_part1_is_reproducible_for_a_seed_and_varies_between_seeds():
    a = [q.id for q in pick_part1(bank(), set(), 8, random.Random(7))]
    b = [q.id for q in pick_part1(bank(), set(), 8, random.Random(7))]
    others = {tuple(q.id for q in pick_part1(bank(), set(), 8, random.Random(s))) for s in range(10)}
    assert a == b and len(others) > 1


def test_part1_rejects_a_bank_that_is_too_small():
    with pytest.raises(NotEnoughContent):
        pick_part1(bank(topics=1, per=3), set(), 8, random.Random(1))


def test_part1_ignores_duplicate_candidates():
    questions = bank(topics=2, per=4)
    assert len(pick_part1(questions + questions, set(), 8, random.Random(1))) == 8


def test_cue_card_prefers_an_unseen_card():
    cards = [CardRef("a", "t"), CardRef("b", "t"), CardRef("c", "t")]
    for seed in range(20):
        assert pick_cue_card(cards, ["a", "b"], random.Random(seed)).id == "c"


def test_cue_card_reuses_the_one_seen_longest_ago_when_all_are_seen():
    cards = [CardRef("a", "t"), CardRef("b", "t"), CardRef("c", "t")]
    assert pick_cue_card(cards, ["b", "c", "a"], random.Random(1)).id == "b"
    assert pick_cue_card(cards, ["b", "c", "a", "b"], random.Random(1)).id == "c"


def test_cue_card_needs_at_least_one_card():
    with pytest.raises(NotEnoughContent):
        pick_cue_card([], [], random.Random(1))
