from datetime import UTC, datetime, timedelta

import pytest

from app.core.exam import (
    ExamConfig,
    ExamError,
    ExamState,
    Phase,
    TurnStatus,
    abandon,
    answer,
    begin_speaking,
    progress,
    seconds_left,
    settle,
    settle_steps,
    start,
)

T0 = datetime(2026, 12, 15, 10, 0, 0, tzinfo=UTC)
CFG = ExamConfig()


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def play_part1(state: ExamState, t: float) -> tuple[ExamState, float]:
    for _ in range(CFG.part1_questions):
        assert state.current_turn is not None
        t += 20
        state = answer(state, state.current_turn.seq, at(t), CFG)
    return state, t


# ---- start and part 1 --------------------------------------------------------------------------
def test_start_asks_the_first_question_with_a_server_deadline():
    s = start(T0, CFG)
    assert s.phase is Phase.PART1 and s.current_turn is not None
    assert (s.current_turn.seq, s.current_turn.part, s.current_turn.status) == (1, 1, TurnStatus.ASKED)
    assert s.phase_deadline_at == at(60)
    assert s.current_turn.accept_until == at(60 + CFG.grace_seconds)  # recording time plus upload grace


def test_each_answer_asks_the_next_question_and_resets_the_clock():
    s = start(T0, CFG)
    s = answer(s, 1, at(30), CFG)
    assert (s.part1_done, s.current_turn.seq, s.phase_deadline_at) == (1, 2, at(30 + 60))


def test_the_last_part1_answer_opens_the_cue_card_with_a_60_second_prep_clock():
    s, t = play_part1(start(T0, CFG), 0)
    assert s.phase is Phase.PART2_PREP and s.current_turn is None and s.part1_done == 8
    assert s.phase_deadline_at == at(t) + timedelta(seconds=60)


# ---- part 2 ------------------------------------------------------------------------------------
def test_preparation_can_be_ended_early_and_the_speaking_clock_is_two_minutes_from_then():
    s, t = play_part1(start(T0, CFG), 0)
    s = begin_speaking(s, at(t + 10), CFG)
    assert s.phase is Phase.PART2_SPEAKING and s.phase_deadline_at == at(t + 10 + 120)
    assert s.current_turn.part == 2 and s.current_turn.accept_until == at(t + 10 + 120 + CFG.grace_seconds)


def test_speaking_cannot_be_started_outside_preparation():
    for s in (start(T0, CFG),):
        with pytest.raises(ExamError) as e:
            begin_speaking(s, at(5), CFG)
        assert e.value.code == "wrong_phase"


def test_answering_part2_moves_to_part3():
    s, t = play_part1(start(T0, CFG), 0)
    s = begin_speaking(s, at(t + 5), CFG)
    s = answer(s, s.current_turn.seq, at(t + 100), CFG)
    assert s.phase is Phase.PART3 and s.current_turn.part == 3 and s.phase_deadline_at == at(t + 100 + 90)


def test_part2_turn_numbers_follow_part1_without_gaps():
    s, t = play_part1(start(T0, CFG), 0)
    s = begin_speaking(s, at(t + 5), CFG)
    assert s.current_turn.seq == CFG.part1_questions + 1


# ---- full run ----------------------------------------------------------------------------------
def test_a_complete_run_ends_in_processing_with_no_clock():
    s, t = play_part1(start(T0, CFG), 0)
    s = begin_speaking(s, at(t + 5), CFG)
    s = answer(s, s.current_turn.seq, at(t + 60), CFG)
    for _ in range(CFG.part3_questions):
        s = answer(s, s.current_turn.seq, at(t + 100), CFG)
    assert s.phase is Phase.PROCESSING and s.current_turn is None and s.phase_deadline_at is None
    assert (s.part1_done, s.part3_done) == (8, 5)


# ---- the server is authoritative ---------------------------------------------------------------
def test_an_answer_after_the_deadline_plus_grace_is_refused():
    s = start(T0, CFG)
    with pytest.raises(ExamError) as e:
        answer(s, 1, at(60 + CFG.grace_seconds + 1), CFG)
    assert e.value.code == "too_late"


def test_an_answer_inside_the_grace_window_is_accepted_for_upload_delay():
    s = start(T0, CFG)
    assert answer(s, 1, at(60 + CFG.grace_seconds), CFG).part1_done == 1


def test_answers_for_the_wrong_turn_cannot_skip_or_replay_questions():
    s = start(T0, CFG)
    for seq in (0, 2, 9, -1):
        with pytest.raises(ExamError) as e:
            answer(s, seq, at(5), CFG)
        assert e.value.code == "wrong_turn"


def test_an_answer_while_nothing_is_asked_is_refused():
    s, t = play_part1(start(T0, CFG), 0)  # now in part 2 preparation
    with pytest.raises(ExamError) as e:
        answer(s, 9, at(t + 1), CFG)
    assert e.value.code == "no_open_question"


def test_a_finished_test_takes_no_more_answers():
    s, t = play_part1(start(T0, CFG), 0)
    s = begin_speaking(s, at(t + 5), CFG)
    s = answer(s, s.current_turn.seq, at(t + 60), CFG)
    for _ in range(CFG.part3_questions):
        s = answer(s, s.current_turn.seq, at(t + 100), CFG)
    with pytest.raises(ExamError) as e:
        answer(s, 99, at(t + 101), CFG)
    assert e.value.code == "test_finished"


# ---- settle: deadlines apply without the learner doing anything --------------------------------
def test_settle_changes_nothing_while_time_remains():
    s = start(T0, CFG)
    assert settle(s, at(30), CFG) == s
    assert settle(s, at(60 + CFG.grace_seconds), CFG) == s  # the last second of grace still counts


def test_a_missed_question_is_skipped_and_the_next_one_is_asked_from_the_deadline_not_from_now():
    s = start(T0, CFG)
    s = settle(s, at(60 + CFG.grace_seconds + 1), CFG)
    assert s.part1_done == 1 and s.current_turn.seq == 2
    assert s.current_turn.asked_at == at(60 + CFG.grace_seconds)  # no extra time is invented for the learner


def test_a_client_that_vanishes_cannot_stall_the_test_it_runs_through_every_deadline():
    cfg = ExamConfig(idle_abandon_minutes=10_000)  # isolate deadline handling from the idle rule
    s = settle(start(T0, cfg), at(3 * 3600), cfg)
    assert (
        s.phase is Phase.PROCESSING and s.current_turn is None
    )  # everything skipped, test moved to evaluation


def test_preparation_time_running_out_starts_speaking_exactly_when_prep_ended():
    s, t = play_part1(start(T0, CFG), 0)
    prep_end = s.phase_deadline_at
    s = settle(s, prep_end + timedelta(seconds=5), CFG)
    assert s.phase is Phase.PART2_SPEAKING and s.phase_started_at == prep_end
    assert s.phase_deadline_at == prep_end + timedelta(seconds=120)  # the learner did not lose or gain time


def test_settle_is_idempotent():
    s = start(T0, CFG)
    once = settle(s, at(400), CFG)
    assert settle(once, at(400), CFG) == once


def test_settle_never_moves_backwards_in_time_or_phase():
    s = answer(start(T0, CFG), 1, at(30), CFG)
    assert settle(s, at(1), CFG) == s  # an earlier "now" (clock skew between servers) changes nothing


# ---- idle and abandonment ----------------------------------------------------------------------
def test_a_learner_who_does_nothing_is_abandoned_not_scored_as_silence():
    s = start(T0, CFG)
    s = settle(s, at(CFG.idle_abandon_minutes * 60 + 1), CFG)
    assert s.phase is Phase.ABANDONED and s.current_turn is None


def test_skipping_alone_does_not_count_as_activity():
    # Questions time out one by one. The learner never acted, so the idle rule must still fire.
    s = settle(start(T0, CFG), at(5 * 60), CFG)
    assert s.part1_done >= 3 and s.last_activity_at == T0
    s = settle(s, at(CFG.idle_abandon_minutes * 60 + 1), CFG)
    assert s.phase is Phase.ABANDONED


def test_answering_counts_as_activity_and_keeps_the_test_alive():
    s = start(T0, CFG)
    for i in range(1, 7):
        s = answer(s, s.current_turn.seq, at(i * 50), CFG)
    assert s.last_activity_at == at(300)
    assert settle(s, at(300 + 9 * 60), CFG).phase is not Phase.ABANDONED


def test_early_start_of_speaking_counts_as_activity_but_automatic_start_does_not():
    s, t = play_part1(start(T0, CFG), 0)
    manual = begin_speaking(s, at(t + 5), CFG)
    assert manual.last_activity_at == at(t + 5)
    auto = settle(s, s.phase_deadline_at + timedelta(seconds=1), CFG)
    assert auto.last_activity_at == s.last_activity_at


# ---- reporting ---------------------------------------------------------------------------------
def test_seconds_left_is_never_negative_and_absent_without_a_clock():
    s = start(T0, CFG)
    assert seconds_left(s, at(10)) == 50 and seconds_left(s, at(500)) == 0
    done, t = play_part1(start(T0, CFG), 0)
    done = begin_speaking(done, at(t + 1), CFG)
    done = answer(done, done.current_turn.seq, at(t + 5), CFG)
    for _ in range(CFG.part3_questions):
        done = answer(done, done.current_turn.seq, at(t + 6), CFG)
    assert seconds_left(done, at(t + 7)) is None


def test_progress_reports_counts_only():
    p = progress(answer(start(T0, CFG), 1, at(5), CFG), CFG)
    assert p == {"part1_total": 8, "part1_done": 1, "part3_total": 5, "part3_done": 0}


def test_configuration_changes_the_test_shape():
    small = ExamConfig(part1_questions=2, part3_questions=1)
    s = start(T0, small)
    s = answer(s, 1, at(5), small)
    s = answer(s, 2, at(10), small)
    assert s.phase is Phase.PART2_PREP
    s = begin_speaking(s, at(11), small)
    s = answer(s, 3, at(20), small)
    s = answer(s, 4, at(30), small)
    assert s.phase is Phase.PROCESSING


# ---- steps and leaving ---------------------------------------------------------------------------
def test_settle_steps_lists_every_skipped_question_in_order():
    s = start(T0, CFG)
    steps = settle_steps(s, at(60 + 15 + 1 + 60 + 15 + 1), CFG)  # two questions run out
    skipped = [(st.finished.seq, st.finished_status) for st in steps if st.finished]
    assert skipped[:2] == [(1, TurnStatus.SKIPPED), (2, TurnStatus.SKIPPED)]
    assert steps[-1].state == settle(s, at(60 + 15 + 1 + 60 + 15 + 1), CFG)


def test_settle_steps_is_empty_when_nothing_is_due():
    assert settle_steps(start(T0, CFG), at(10), CFG) == []


def test_settle_steps_reports_the_open_question_when_the_learner_went_idle():
    s = start(T0, CFG)
    steps = settle_steps(s, at(60 * 60), CFG)
    assert steps[-1].state.phase is Phase.ABANDONED
    assert all(st.state.phase is not Phase.COMPLETED for st in steps)
    # every question that was asked has exactly one ending
    ended = [st.finished.seq for st in steps if st.finished]
    assert len(ended) == len(set(ended))


def test_leaving_abandons_the_test_and_closes_the_open_question():
    s = start(T0, CFG)
    step = abandon(s, at(30))
    assert step.state.phase is Phase.ABANDONED and step.state.current_turn is None
    assert step.finished is not None and step.finished.seq == 1 and step.finished_status is TurnStatus.SKIPPED


def test_leaving_during_preparation_has_no_open_question():
    s, t = play_part1(start(T0, CFG), 0)
    assert s.phase is Phase.PART2_PREP
    step = abandon(s, at(t + 5))
    assert step.state.phase is Phase.ABANDONED and step.finished is None


def test_a_finished_test_cannot_be_abandoned():
    s = abandon(start(T0, CFG), at(1)).state
    with pytest.raises(ExamError) as err:
        abandon(s, at(2))
    assert err.value.code == "test_finished"
