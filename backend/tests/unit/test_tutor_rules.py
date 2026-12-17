from app.core.tutor import (
    KEEP_RECENT_AFTER_SUMMARY,
    MAX_CORRECTIONS_PER_TURN,
    MODE_IDS,
    MODES,
    RECENT_MESSAGES,
    SUMMARISE_WHEN_UNSUMMARISED_OVER,
    Msg,
    RawCorrection,
    effective_level,
    level_guidance,
    mode_instruction,
    plan_summary,
    recent_history,
    render_history,
    should_report,
    speaking_seconds_for,
    usable_corrections,
)


def convo(n: int) -> list[Msg]:
    return [Msg(i, "user" if i % 2 else "assistant", f"message {i}") for i in range(1, n + 1)]


def test_there_are_nine_modes_each_with_a_label_description_and_instruction():
    assert len(MODES) == 9 and len(set(MODE_IDS)) == 9
    assert set(MODE_IDS) == {
        "casual",
        "daily",
        "academic",
        "business",
        "job_interview",
        "ielts",
        "travel",
        "debate",
        "storytelling",
    }
    for m in MODES:
        assert m.label and m.description and len(mode_instruction(m.id)) > 30


def test_the_ielts_style_mode_says_it_gives_no_band_score():
    assert "do not give a band score" in mode_instruction("ielts")


def test_a_missing_or_unknown_level_falls_back_to_b1():
    assert effective_level(None) == "B1" and effective_level("Z9") == "B1" and effective_level("C1") == "C1"
    assert level_guidance(None) == level_guidance("B1")
    assert level_guidance("A1") != level_guidance("C2")


def test_the_tutor_sees_only_recent_unsummarised_messages():
    shown = recent_history(convo(30), summarized_through=10)
    assert len(shown) == RECENT_MESSAGES and shown[-1].seq == 30
    assert all(m.seq > 10 for m in shown)
    assert [m.seq for m in recent_history(convo(5), 0)] == [1, 2, 3, 4, 5]


def test_history_is_rendered_with_roles_and_the_summary_first():
    text = render_history([Msg(1, "assistant", "Hello"), Msg(2, "user", "Hi")], "She likes football.")
    assert text.splitlines() == [
        "Summary of the earlier conversation: She likes football.",
        "TUTOR: Hello",
        "LEARNER: Hi",
    ]
    assert "just started" in render_history([], None)


def test_summarising_waits_until_there_is_enough_history_then_keeps_the_recent_turns():
    assert plan_summary(convo(SUMMARISE_WHEN_UNSUMMARISED_OVER), 0) is None
    old, through = plan_summary(convo(SUMMARISE_WHEN_UNSUMMARISED_OVER + 1), 0)  # type: ignore[misc]
    assert through == SUMMARISE_WHEN_UNSUMMARISED_OVER + 1 - KEEP_RECENT_AFTER_SUMMARY
    assert old[0].seq == 1 and old[-1].seq == through


def test_messages_already_summarised_are_not_summarised_again():
    messages = convo(30)
    first = plan_summary(messages, 0)
    assert first is not None
    again = plan_summary(messages, first[1])
    assert again is None or again[0][0].seq > first[1]


def c(said: str, better: str) -> RawCorrection:
    return RawCorrection(said, better, "Because.")


def test_corrections_must_quote_what_the_learner_said():
    kept, dropped = usable_corrections(
        [c("he go to school", "he goes to school"), c("I was happy yesterday", "I felt happy yesterday")],
        "Yesterday he go to school every day.",
        "instant",
    )
    assert [k.said for k in kept] == ["he go to school"] and dropped == 1


def test_a_correction_that_changes_nothing_is_dropped():
    kept, dropped = usable_corrections([c("I like it.", "I like it")], "I like it", "instant")
    assert kept == [] and dropped == 1


def test_natural_mode_shows_no_corrections_during_the_conversation():
    kept, dropped = usable_corrections([c("he go", "he goes")], "he go home", "natural")
    assert kept == [] and dropped == 1


def test_no_more_than_three_corrections_and_no_duplicates():
    many = [c(f"word{i} wrong", f"word{i} right") for i in range(6)]
    text = " ".join(f"word{i} wrong" for i in range(6))
    kept, _ = usable_corrections(many + [many[0]], text, "instant")
    assert len(kept) == MAX_CORRECTIONS_PER_TURN


def test_a_spoken_turn_is_charged_whole_seconds_and_at_least_one():
    assert (
        speaking_seconds_for(1) == 1 and speaking_seconds_for(1000) == 1 and speaking_seconds_for(1001) == 2
    )
    assert speaking_seconds_for(0) == 1 and speaking_seconds_for(61_500) == 62


def test_a_report_needs_a_few_learner_turns():
    assert not should_report(2) and should_report(3)
