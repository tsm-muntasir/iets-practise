from app.core.evaluation_rules import (
    MIN_ANSWERED_TURNS,
    MIN_TOTAL_WORDS,
    assemble_overall,
    combine_timed_words,
    insufficient_speech,
    reliability_warnings,
    verify_quotes,
)
from app.core.speech_signals import TimedWord, fluency_signals


def words(*spans: tuple[str, int, int]) -> list[TimedWord]:
    return [TimedWord(w, s, e, 0.9) for w, s, e in spans]


def test_answers_are_joined_end_to_end_so_the_examiner_gap_is_not_a_pause():
    a = words(("hello", 5000, 5400), ("there", 5500, 5900))  # this answer started 5 s into its recording
    b = words(("second", 100, 600), ("answer", 700, 1200))
    joined = combine_timed_words([a, b])
    assert [w.word for w in joined] == ["hello", "there", "second", "answer"]
    assert joined[0].start_ms == 0 and joined[1].end_ms == 900
    assert joined[2].start_ms == 900  # directly after the first answer
    signals = fluency_signals(joined)
    assert signals["pause_count"] == 0


def test_a_real_pause_inside_an_answer_is_kept():
    a = words(("one", 0, 300), ("two", 2300, 2600))
    joined = combine_timed_words([a])
    assert fluency_signals(joined)["long_pause_count"] == 1


def test_empty_answers_are_skipped_when_joining():
    assert combine_timed_words([[], words(("x", 10, 20))])[0].start_ms == 0
    assert combine_timed_words([]) == []


def test_too_few_answers_or_too_few_words_is_insufficient():
    assert insufficient_speech(500, MIN_ANSWERED_TURNS - 1) == "too_few_answers"
    assert insufficient_speech(MIN_TOTAL_WORDS - 1, MIN_ANSWERED_TURNS) == "too_little_speech"
    assert insufficient_speech(MIN_TOTAL_WORDS, MIN_ANSWERED_TURNS) is None


def test_quotes_must_have_been_said_by_the_learner():
    said = "I usually go to the market on Saturdays because it is cheaper than the supermarket."
    found, missing = verify_quotes(
        ["go to the market on Saturdays", "i usually go to the market", "I adore the opera house"], said
    )
    assert found == ["go to the market on Saturdays", "i usually go to the market"]
    assert missing == ["I adore the opera house"]


def test_a_quote_copied_from_the_question_is_not_evidence():
    assert verify_quotes(["Describe a place you like"], "I like the park near my house very much") == (
        [],
        ["Describe a place you like"],
    )


def test_overall_uses_only_assessed_criteria_and_says_how_many():
    three = {
        "fluency_coherence": 6.0,
        "lexical_resource": 6.5,
        "grammar_range_accuracy": 6.0,
        "pronunciation": None,
    }
    assert assemble_overall(three) == (6.0, "3_of_4")  # mean 6.17 rounds down to 6.0
    four = {**three, "pronunciation": 6.5}
    assert assemble_overall(four) == (6.5, "4_of_4")  # mean 6.25 rounds up to 6.5
    assert assemble_overall({}) == (None, "0_of_4")


def test_the_report_always_says_pronunciation_was_not_assessed_and_scores_are_uncalibrated():
    codes = [
        w.code
        for w in reliability_warnings(
            mean_confidence=0.95,
            low_confidence_fraction=0.0,
            has_word_timings=True,
            answered_turns=15,
            total_turns=15,
            total_words=900,
        )
    ]
    assert codes == ["pronunciation_not_assessed", "not_calibrated"]


def test_warnings_appear_for_low_confidence_missing_timings_skips_and_short_samples():
    codes = [
        w.code
        for w in reliability_warnings(
            mean_confidence=0.6,
            low_confidence_fraction=0.4,
            has_word_timings=False,
            answered_turns=10,
            total_turns=15,
            total_words=180,
        )
    ]
    assert codes[:4] == [
        "low_transcript_confidence",
        "no_word_timings",
        "unanswered_questions",
        "short_sample",
    ]


def test_one_low_confidence_signal_is_enough_to_warn():
    base = {"has_word_timings": True, "answered_turns": 15, "total_turns": 15, "total_words": 900}
    assert (
        reliability_warnings(mean_confidence=0.5, low_confidence_fraction=0.0, **base)[0].code
        == "low_transcript_confidence"
    )
    assert (
        reliability_warnings(mean_confidence=0.95, low_confidence_fraction=0.3, **base)[0].code
        == "low_transcript_confidence"
    )
    assert (
        reliability_warnings(mean_confidence=None, low_confidence_fraction=None, **base)[0].code
        == "pronunciation_not_assessed"
    )
