from datetime import UTC, date, datetime, timedelta

from app.core.analytics import (
    ScorePoint,
    Totals,
    compare,
    month_bounds,
    progress_to_target,
    segments,
    sum_by_week,
    totals_delta,
    week_starts,
    window_start,
    within_window,
)
from app.core.recommendations import Facts, recommend

T0 = datetime(2026, 11, 2, 10, 0, tzinfo=UTC)  # a Monday


def point(
    i: int,
    overall: float | None = 6.0,
    rubric: str = "r1",
    method: str = "m1",
    bands=None,
    days: int | None = None,
):
    at = T0 + timedelta(days=i if days is None else days)
    return ScorePoint(
        id=f"p{i}",
        at=at,
        day=at.date(),
        overall=overall,
        bands=bands
        if bands is not None
        else {"fluency_coherence": 6.0, "lexical_resource": 6.0, "grammar_range_accuracy": 6.0},
        rubric_version=rubric,
        scoring_method=method,
    )


# ---- the comparability rule -------------------------------------------------------------------
def test_scores_from_one_method_form_one_continuous_segment():
    segs = segments([point(1), point(2), point(3)])
    assert len(segs) == 1 and [p.id for p in segs[0].points] == ["p1", "p2", "p3"]


def test_the_series_is_cut_where_the_scoring_method_changes():
    segs = segments([point(1), point(2), point(3, method="m2"), point(4, method="m2")])
    assert [(s.scoring_method, [p.id for p in s.points]) for s in segs] == [
        ("m1", ["p1", "p2"]),
        ("m2", ["p3", "p4"]),
    ]


def test_a_change_of_rubric_version_cuts_the_series_too():
    segs = segments([point(1), point(2, rubric="r2")])
    assert len(segs) == 2 and (segs[0].rubric_version, segs[1].rubric_version) == ("r1", "r2")


def test_going_back_to_an_earlier_method_does_not_rejoin_the_old_segment():
    segs = segments([point(1), point(2, method="m2"), point(3)])
    assert [len(s.points) for s in segs] == [1, 1, 1]  # the first and third are not joined across the gap


def test_segments_are_ordered_by_time_whatever_the_input_order():
    segs = segments([point(3), point(1), point(2)])
    assert [p.id for p in segs[0].points] == ["p1", "p2", "p3"]
    assert segments([]) == []


def test_two_attempts_are_compared_only_when_scored_the_same_way():
    older = point(
        1,
        overall=5.5,
        bands={"fluency_coherence": 5.5, "lexical_resource": 5.0, "grammar_range_accuracy": 6.0},
    )
    newer = point(
        2,
        overall=6.0,
        bands={"fluency_coherence": 6.5, "lexical_resource": 5.0, "grammar_range_accuracy": 6.0},
    )
    result = compare(older, newer)
    assert result.comparable and result.overall_change == 0.5
    assert result.changes == {
        "fluency_coherence": 1.0,
        "lexical_resource": 0.0,
        "grammar_range_accuracy": 0.0,
    }


def test_a_comparison_across_methods_says_why_it_is_refused_and_gives_no_numbers():
    result = compare(point(1), point(2, method="m2"))
    assert not result.comparable and result.overall_change is None and result.changes == {}
    assert "different versions" in (result.reason or "")


def test_a_criterion_assessed_in_only_one_attempt_is_left_out_of_the_comparison():
    older = point(1, bands={"fluency_coherence": 6.0, "lexical_resource": 6.0})
    newer = point(2, bands={"fluency_coherence": 6.5, "lexical_resource": 6.0, "grammar_range_accuracy": 7.0})
    assert set(compare(older, newer).changes) == {"fluency_coherence", "lexical_resource"}


def test_progress_to_target_is_the_share_of_the_way_clamped_to_zero_and_one():
    assert progress_to_target(5.0, 6.0, 7.0) == 0.5
    assert progress_to_target(5.0, 4.5, 7.0) == 0.0  # slipped back: no negative progress
    assert progress_to_target(5.0, 7.5, 7.0) == 1.0
    assert (
        progress_to_target(7.0, 7.0, 7.0) is None
    )  # already at the target when starting: nothing to measure
    assert progress_to_target(None, 6.0, 7.0) is None and progress_to_target(5.0, 6.0, None) is None


# ---- weeks and months ---------------------------------------------------------------------------
def test_weeks_run_oldest_first_and_end_with_the_current_week():
    starts = week_starts(date(2026, 12, 17), 4)  # a Thursday
    assert starts == [date(2026, 11, 23), date(2026, 11, 30), date(2026, 12, 7), date(2026, 12, 14)]
    assert all(s.weekday() == 0 for s in starts)


def test_sums_by_week_fill_empty_weeks_with_zero_and_ignore_days_outside_the_window():
    starts = week_starts(date(2026, 12, 17), 3)  # 30 Nov, 7 Dec, 14 Dec
    items = [
        (date(2026, 12, 1), 10.0),
        (date(2026, 12, 3), 5.0),
        (date(2026, 12, 17), 2.5),
        (date(2026, 10, 1), 99.0),
    ]
    assert sum_by_week(items, starts) == [15.0, 0.0, 2.5]


def test_sparse_and_empty_data_give_zeros_not_gaps_or_errors():
    assert sum_by_week([], week_starts(date(2026, 12, 17), 3)) == [0.0, 0.0, 0.0]


def test_month_bounds_handle_december_and_leap_years():
    assert month_bounds(2026, 12) == (date(2026, 12, 1), date(2026, 12, 31))
    assert month_bounds(2028, 2) == (date(2028, 2, 1), date(2028, 2, 29))
    assert month_bounds(2026, 2)[1] == date(2026, 2, 28)


def test_period_deltas_are_current_minus_previous():
    cur = Totals(5, 40.5, 6, 1, 5, 12, 30, 3)
    prev = Totals(3, 20.0, 4, 0, 4, 20, 10, 7)
    assert totals_delta(cur, prev) == {
        "practice_days": 2,
        "speaking_minutes": 20.5,
        "sessions": 2,
        "words_added": -8,
        "word_reviews": 20,
        "mistakes": -4,
    }


def test_the_plans_history_window_cuts_off_older_days():
    today = date(2026, 12, 17)
    start = window_start(today, 7)
    assert (
        start == date(2026, 12, 11)
        and within_window(date(2026, 12, 11), start)
        and not within_window(date(2026, 12, 10), start)
    )
    assert window_start(today, None) is None and within_window(date(2000, 1, 1), None)


# ---- recommendations -----------------------------------------------------------------------------
def facts(**over) -> Facts:
    base = {
        "latest_bands": {},
        "weak_pattern_label": None,
        "weak_pattern_count": 0,
        "due_words": 0,
        "days_since_practice": 0,
        "mock_tests_taken": 1,
    }
    return Facts(**{**base, **over})


def test_a_learner_who_never_practised_is_pointed_at_the_tutor_and_nothing_else_is_invented():
    recs = recommend(facts(days_since_practice=None, mock_tests_taken=0))
    assert [r.kind for r in recs] == ["start"]


def test_nothing_is_recommended_when_there_is_nothing_to_say():
    assert recommend(facts()) == []


def test_the_weakest_criterion_is_named_only_when_it_clearly_trails_and_is_marked_as_an_estimate():
    close = recommend(
        facts(latest_bands={"fluency_coherence": 6.0, "lexical_resource": 6.0, "grammar_range_accuracy": 6.0})
    )
    assert close == []
    far = recommend(
        facts(latest_bands={"fluency_coherence": 6.5, "lexical_resource": 5.5, "grammar_range_accuracy": 6.5})
    )
    assert [(r.kind, r.path, r.estimated) for r in far] == [("criterion", "/app/vocabulary", True)]
    assert "5.5" in far[0].reason and "6.5" in far[0].reason


def test_a_single_assessed_criterion_cannot_be_called_the_weakest():
    assert recommend(facts(latest_bands={"fluency_coherence": 4.0})) == []


def test_every_recommendation_states_a_fact_and_there_are_at_most_four():
    recs = recommend(
        facts(
            latest_bands={"fluency_coherence": 7.0, "lexical_resource": 5.0, "grammar_range_accuracy": 6.0},
            weak_pattern_label="Verb tenses",
            weak_pattern_count=4,
            due_words=9,
            days_since_practice=5,
            mock_tests_taken=0,
        )
    )
    assert len(recs) == 4 and all(r.reason for r in recs)
    assert [r.kind for r in recs] == ["return", "criterion", "grammar", "vocabulary"]
    assert "5 days ago" in recs[0].reason and "4 times" in recs[2].reason and "9 words" in recs[3].reason


def test_a_learner_with_no_mock_test_is_invited_to_take_one_but_not_before_they_have_practised():
    assert [r.kind for r in recommend(facts(mock_tests_taken=0))] == ["mock"]
    assert recommend(facts(mock_tests_taken=0, days_since_practice=None))[0].kind == "start"
