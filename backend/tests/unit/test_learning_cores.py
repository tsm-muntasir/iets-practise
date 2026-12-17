from datetime import UTC, date, datetime, timedelta

import pytest

from app.core.daily_plan import Facts, plan_day, todays_minutes
from app.core.grammar import Mistake, normalise_category, sentence_key, summarise, weakest
from app.core.srs import MIN_EASE, CardState, due_at, is_learned, next_state, status_for
from app.core.streaks import local_day, streak_stats, week_start, zone


# ---- SM-2 --------------------------------------------------------------------------------------
def test_first_and_second_successes_are_one_and_six_days_then_the_interval_grows_by_the_ease():
    s = next_state(CardState(), 4)
    assert (s.repetitions, s.interval_days) == (1, 1)
    s = next_state(s, 4)
    assert (s.repetitions, s.interval_days) == (2, 6)
    s = next_state(s, 4)
    assert s.repetitions == 3 and s.interval_days == round(6 * s.ease)


def test_a_perfect_answer_raises_the_ease_and_a_hesitant_pass_lowers_it():
    assert next_state(CardState(), 5).ease == 2.6
    assert next_state(CardState(), 4).ease == 2.5
    assert next_state(CardState(), 3).ease == 2.36


def test_a_failure_starts_the_card_again_without_touching_the_ease():
    learned = CardState(ease=2.1, interval_days=30, repetitions=5, lapses=0)
    s = next_state(learned, 1)
    assert (s.repetitions, s.interval_days, s.ease, s.lapses) == (0, 1, 2.1, 1)
    assert next_state(s, 2).lapses == 2


def test_the_ease_never_drops_below_the_floor():
    s = CardState(ease=1.35, interval_days=6, repetitions=2)
    for _ in range(10):
        s = next_state(s, 3)
    assert s.ease == MIN_EASE


def test_quality_must_be_between_zero_and_five():
    for bad in (-1, 6):
        with pytest.raises(ValueError):
            next_state(CardState(), bad)


def test_due_date_and_status_follow_the_state():
    now = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)
    assert due_at(now, CardState(interval_days=6)) == now + timedelta(days=6)
    assert status_for(CardState()) == "new"
    assert status_for(CardState(interval_days=6, repetitions=2)) == "learning"
    assert status_for(CardState(interval_days=21, repetitions=4)) == "learned" and is_learned(
        CardState(interval_days=21)
    )
    assert (
        status_for(next_state(CardState(interval_days=40, repetitions=6), 0)) == "learning"
    )  # a lapse un-learns it


def test_a_long_run_of_good_answers_grows_the_interval_and_is_reproducible():
    s = CardState()
    seen = []
    for _ in range(8):
        s = next_state(s, 4)
        seen.append(s.interval_days)
    assert seen == [1, 6, 15, 38, 95, 238, 595, 1488]


# ---- streaks and time zones ----------------------------------------------------------------------
def test_a_day_belongs_to_the_learners_own_calendar():
    late = datetime(2026, 12, 17, 23, 30, tzinfo=UTC)
    assert local_day(late, "UTC") == date(2026, 12, 17)
    assert local_day(late, "Asia/Dhaka") == date(2026, 12, 18)  # already tomorrow in Bangladesh (UTC+6)
    assert local_day(late, "America/Los_Angeles") == date(2026, 12, 17)
    early = datetime(2026, 12, 17, 3, 0, tzinfo=UTC)
    assert local_day(early, "America/New_York") == date(2026, 12, 16)


def test_daylight_saving_changes_do_not_shift_the_day():
    before = datetime(2026, 3, 8, 6, 59, tzinfo=UTC)  # 01:59 in New York, just before the clocks go forward
    after = datetime(2026, 3, 8, 7, 1, tzinfo=UTC)  # 03:01 the same morning
    assert local_day(before, "America/New_York") == local_day(after, "America/New_York") == date(2026, 3, 8)


def test_an_unknown_zone_falls_back_to_utc_and_naive_times_are_refused():
    assert zone("Not/AZone").key == "UTC" and zone(None).key == "UTC"
    with pytest.raises(ValueError):
        local_day(datetime(2026, 12, 17), "UTC")


def d(n: int) -> date:
    return date(2026, 12, 1) + timedelta(days=n - 1)


def test_the_streak_counts_consecutive_days_ending_today():
    stats = streak_stats({d(15), d(16), d(17)}, d(17))
    assert (stats.current, stats.active_today) == (3, True)


def test_a_streak_survives_until_a_whole_day_is_missed():
    assert streak_stats({d(15), d(16)}, d(17)).current == 2  # not practised yet today, still alive
    assert streak_stats({d(15), d(16)}, d(18)).current == 0  # a full day with nothing
    assert streak_stats(set(), d(17)).current == 0


def test_a_gap_breaks_the_run_and_longest_remembers_the_best():
    stats = streak_stats({d(1), d(2), d(3), d(4), d(10), d(11)}, d(11))
    assert (stats.current, stats.longest) == (2, 4)


def test_days_this_week_start_on_monday():
    assert week_start(date(2026, 12, 17)) == date(2026, 12, 14)  # a Thursday
    stats = streak_stats({date(2026, 12, 13), date(2026, 12, 14), date(2026, 12, 17)}, date(2026, 12, 17))
    assert stats.days_this_week == 2  # Sunday the 13th belongs to the week before


# ---- grammar patterns -----------------------------------------------------------------------------
T0 = datetime(2026, 12, 1, tzinfo=UTC)


def m(category: str, said: str, day: int) -> Mistake:
    return Mistake(category, said, "fixed", "because", T0 + timedelta(days=day))


def test_categories_are_normalised_and_unknown_ones_become_other():
    assert normalise_category("Subject-Verb Agreement") == "subject_verb_agreement"
    assert normalise_category("tense") == "tense"
    assert normalise_category("collocations") == "other" and normalise_category(None) == "other"


def test_the_same_sentence_written_differently_has_one_key():
    assert sentence_key("He  go to school!") == sentence_key("he go to school")


def test_patterns_are_ordered_by_count_then_recency_and_keep_three_recent_examples():
    patterns = summarise(
        [m("tense", f"t{i}", i) for i in range(5)]
        + [m("article", "a1", 1), m("article", "a2", 9), m("other", "o", 3)]
    )
    assert [p.category for p in patterns] == ["tense", "article", "other"]
    assert patterns[0].count == 5 and patterns[0].repeated
    assert [e.said for e in patterns[0].examples] == ["t4", "t3", "t2"]
    assert patterns[1].last_seen == T0 + timedelta(days=9) and not patterns[2].repeated


def test_the_weakest_pattern_must_repeat_and_is_never_the_catch_all():
    assert weakest(summarise([m("tense", "x", 1)])) is None
    assert weakest(summarise([m("other", "x", 1), m("other", "y", 2), m("other", "z", 3)])) is None
    found = weakest(summarise([m("article", "x", 1), m("article", "y", 2), m("tense", "z", 3)]))
    assert found is not None and found.category == "article"


# ---- the day's plan -----------------------------------------------------------------------------
def facts(**over) -> Facts:
    base = {
        "due_cards": 0,
        "weak_category": None,
        "weak_label": None,
        "weak_count": 0,
        "daily_minutes": 15,
        "weekday": 0,
        "mock_allowed": True,
        "days_since_mock": 2,
        "done_today": frozenset(),
    }
    return Facts(**{**base, **over})


def test_with_nothing_known_the_plan_is_just_a_conversation():
    tasks = plan_day(facts())
    assert [t.kind for t in tasks] == ["tutor"] and tasks[0].suggested_mode == "casual"


def test_every_task_says_why_it_is_there_from_a_real_fact():
    tasks = plan_day(
        facts(
            due_cards=12,
            weak_category="article",
            weak_label="Articles (a, an, the)",
            weak_count=4,
            daily_minutes=60,
        )
    )
    by_kind = {t.kind: t for t in tasks}
    assert "12 words are due" in by_kind["vocabulary_review"].reason
    assert "4 times" in by_kind["grammar_practice"].reason
    assert by_kind["grammar_practice"].title == "Practise: articles (a, an, the)"


def test_the_plan_fits_the_time_the_learner_has():
    tasks = plan_day(
        facts(due_cards=20, weak_category="tense", weak_label="Verb tenses", weak_count=3, daily_minutes=10)
    )
    assert [t.kind for t in tasks] == ["vocabulary_review"] and todays_minutes(tasks) <= 10


def test_there_is_always_at_least_one_task_even_with_a_tiny_budget():
    assert len(plan_day(facts(daily_minutes=5, due_cards=0))) == 1


def test_a_mock_test_is_suggested_only_with_time_an_allowance_and_a_week_since_the_last():
    assert "mock_test" not in [t.kind for t in plan_day(facts(daily_minutes=60, days_since_mock=3))]
    assert "mock_test" not in [
        t.kind for t in plan_day(facts(daily_minutes=60, days_since_mock=9, mock_allowed=False))
    ]
    assert "mock_test" not in [t.kind for t in plan_day(facts(daily_minutes=15, days_since_mock=9))]
    assert "mock_test" in [t.kind for t in plan_day(facts(daily_minutes=60, days_since_mock=None))]


def test_finished_tasks_stay_listed_as_done_and_do_not_use_up_the_time():
    tasks = plan_day(facts(due_cards=10, daily_minutes=15, done_today=frozenset({"vocabulary_review"})))
    done = {t.kind: t.done for t in tasks}
    assert done["vocabulary_review"] is True and done["tutor"] is False


def test_the_tutor_suggestion_changes_with_the_weekday():
    assert len({plan_day(facts(weekday=w))[0].suggested_mode for w in range(7)}) == 7
