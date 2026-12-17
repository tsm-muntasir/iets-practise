import json
import struct

import pytest

from app.core.audio import (
    base_type,
    check_declared_type,
    parse_ffmpeg_progress_time,
    parse_ffprobe_duration,
    sniff_container,
    wav_duration_ms,
)
from app.core.speech_signals import (
    TimedWord,
    fluency_signals,
    lexical_signals,
    syntax_signals,
    tokenize,
)
from app.core.text_match import normalise, quote_in_transcript


def words(spec: list[tuple[str, int, int]], conf: float | None = 0.95) -> list[TimedWord]:
    return [TimedWord(w, s, e, conf) for w, s, e in spec]


# ---- fluency signals ---------------------------------------------------------------------------
def test_speaking_rate_comes_from_timestamps_not_from_the_text():
    # 6 words over 3 seconds is 120 words per minute.
    w = words(
        [
            ("one", 0, 400),
            ("two", 500, 900),
            ("three", 1000, 1400),
            ("four", 1500, 1900),
            ("five", 2000, 2400),
            ("six", 2500, 3000),
        ]
    )
    s = fluency_signals(w)
    assert s["word_count"] == 6 and s["speaking_span_seconds"] == 3.0 and s["words_per_minute"] == 120.0


def test_pauses_are_gaps_between_words_and_short_gaps_do_not_count():
    w = words([("a", 0, 300), ("b", 400, 700), ("c", 1400, 1700), ("d", 3500, 3800)])  # gaps: 100, 700, 1800
    s = fluency_signals(w)
    assert s["pause_count"] == 2 and s["long_pause_count"] == 1
    assert s["max_pause_seconds"] == 1.8 and s["mean_pause_seconds"] == 1.25
    assert s["mean_words_between_pauses"] == round(4 / 3, 1)
    assert s["pause_ratio"] == round((700 + 1800) / 3800, 3)


def test_no_pauses_gives_zero_not_none_because_the_timing_is_known():
    s = fluency_signals(words([("a", 0, 300), ("b", 350, 700)]))
    assert s["pause_count"] == 0 and s["mean_pause_seconds"] == 0.0 and s["max_pause_seconds"] == 0.0


def test_overlapping_words_never_produce_negative_gaps():
    s = fluency_signals(words([("a", 0, 500), ("b", 400, 900), ("c", 900, 1300)]))
    assert s["pause_count"] == 0


def test_unsorted_input_is_handled():
    a = fluency_signals(words([("a", 0, 300), ("b", 1400, 1700)]))
    b = fluency_signals(words([("b", 1400, 1700), ("a", 0, 300)]))
    assert a == b and a["pause_count"] == 1


def test_fillers_and_immediate_repetitions_are_counted_as_lower_bounds():
    w = words(
        [
            ("I", 0, 100),
            ("um", 150, 300),
            ("went", 350, 500),
            ("to", 550, 600),
            ("to", 650, 700),
            ("the", 750, 800),
            ("uh", 850, 900),
            ("market", 950, 1200),
        ]
    )
    s = fluency_signals(w)
    assert (
        s["filler_count"] == 2 and s["immediate_repetitions"] == 1
    )  # "to to"; "um um" would not count as a repetition
    assert s["fillers_per_100_words"] == 25.0


def test_confidence_is_summarised_when_present_and_absent_otherwise():
    s = fluency_signals(
        [
            TimedWord("a", 0, 100, 0.9),
            TimedWord("b", 200, 300, 0.5),
            TimedWord("c", 400, 500, 0.4),
            TimedWord("d", 600, 700, 1.0),
        ]
    )
    assert s["mean_confidence"] == 0.7 and s["low_confidence_fraction"] == 0.5
    assert fluency_signals(words([("a", 0, 100)], conf=None))["mean_confidence"] is None


def test_empty_and_untimed_input_report_unknown_instead_of_guessing():
    empty = fluency_signals([])
    assert empty["word_count"] == 0 and empty["words_per_minute"] is None and empty["pause_count"] is None
    blank = fluency_signals(words([("  ", 0, 10)]))
    assert blank["word_count"] == 0
    zero_span = fluency_signals(words([("a", 500, 500), ("b", 500, 500)]))
    assert (
        zero_span["word_count"] == 2
        and zero_span["words_per_minute"] is None
        and zero_span["pause_count"] is None
    )


# ---- lexical signals ---------------------------------------------------------------------------
def test_short_answers_use_plain_ratio_and_say_it_is_not_reliable():
    r = lexical_signals("the cat sat on the mat")
    assert r["token_count"] == 6 and r["unique_words"] == 5 and r["mattr_reliable"] is False
    assert r["mattr"] == round(5 / 6, 3)


def test_long_answers_use_a_length_independent_measure():
    varied = " ".join(f"word{i}" for i in range(120)).replace("word", "w")  # tokenizer keeps letters only
    varied = " ".join(chr(97 + i % 26) * (1 + i // 26) for i in range(120))
    repetitive = " ".join(["same thing again"] * 40)
    v, r = lexical_signals(varied), lexical_signals(repetitive)
    assert v["mattr_reliable"] and r["mattr_reliable"]
    assert v["mattr"] > 0.9 and r["mattr"] < 0.2


def test_a_long_answer_is_not_punished_for_length():
    base = "i like to travel because new places teach me many things about people and food and history and nature "
    short = lexical_signals(base * 2)["mattr"]
    long = lexical_signals(base * 8)["mattr"]
    assert abs(short - long) < 0.12  # a plain type-token ratio would fall sharply here


def test_repeated_content_words_ignore_function_words():
    r = lexical_signals("good food good people good place and the and the and the")
    assert r["most_repeated_content_words"] == ["good"]


def test_empty_text():
    assert lexical_signals("")["mattr"] is None and lexical_signals("")["token_count"] == 0


# ---- syntax signals ----------------------------------------------------------------------------
def test_sentence_length_and_subordination():
    text = "I live in Dhaka. I moved here because my father works in a bank which is near the river, and I like it."
    s = syntax_signals(text)
    assert s["sentence_count"] == 2 and s["max_sentence_words"] == 19
    assert s["subordinators_per_sentence"] == 1.0  # "because" and "which" over two sentences
    assert s["share_sentences_15_plus_words"] == 0.5


def test_no_sentences_means_unknown():
    s = syntax_signals("   ")
    assert s["sentence_count"] == 0 and s["mean_sentence_words"] is None


def test_tokenizer_keeps_contractions_and_drops_numbers_and_punctuation():
    assert tokenize("I don't know, 42 times!") == ["i", "don't", "know", "times"]


# ---- quote matching ----------------------------------------------------------------------------
T = "Well, I think my hometown is quite a lovely place because it's near the sea. People are very friendly there."


@pytest.mark.parametrize(
    "quote",
    [
        "my hometown is quite a lovely place",
        "MY HOMETOWN IS QUITE A LOVELY PLACE",
        "it's near the sea",
        "it\u2019s near the sea",
        "People are very friendly",
        "hometown,  is quite   a lovely",
    ],
)
def test_genuine_quotes_match_despite_case_punctuation_and_spacing(quote):
    assert quote_in_transcript(quote, T)


@pytest.mark.parametrize(
    "quote",
    [
        "my hometown is a really lovely place",
        "I love my hometown",
        "friendly people there are",
        "the sea near",
        "he",
        "very friendly there too",
    ],
)
def test_invented_paraphrased_reordered_or_extended_quotes_do_not_match(quote):
    assert not quote_in_transcript(quote, T)


def test_matching_is_by_whole_words():
    assert not quote_in_transcript("hometown is quit", T)  # a fragment of "quite"
    assert not quote_in_transcript("ometown is quite a", T)


def test_very_short_quotes_prove_nothing():
    assert not quote_in_transcript("very friendly", T)  # two words
    assert quote_in_transcript("very friendly there", T)
    assert quote_in_transcript("very friendly", T, min_words=2)


def test_normalise():
    assert normalise("  Don\u2019t   STOP\u2014now! ") == "don't stop now"


# ---- audio -------------------------------------------------------------------------------------
def wav(seconds: float, rate: int = 16000, channels: int = 1) -> bytes:
    n = int(seconds * rate) * 2 * channels
    header = (
        b"RIFF"
        + struct.pack("<I", 36 + n)
        + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, channels, rate, rate * 2 * channels, 2 * channels, 16)
    )
    return header + b"data" + struct.pack("<I", n) + b"\x00" * n


def test_wav_duration_is_read_from_the_header():
    assert wav_duration_ms(wav(2.5)) == 2500
    assert wav_duration_ms(wav(1.0, rate=44100, channels=2)) == 1000


def test_wav_duration_is_bounded_by_the_bytes_actually_present():
    data = bytearray(wav(10))
    data[40:44] = struct.pack("<I", 4_000_000_000)  # a header that claims far more than exists
    assert wav_duration_ms(bytes(data)) == 10_000


@pytest.mark.parametrize("junk", [b"", b"RIFF", b"not a wav", wav(1)[:30]])
def test_unreadable_wav_gives_none(junk):
    assert wav_duration_ms(junk) is None


def test_container_is_identified_by_content_not_by_name():
    assert sniff_container(wav(0.1)) == "wav"
    assert sniff_container(b"\x1a\x45\xdf\xa3" + b"\x00" * 20) == "webm"
    assert sniff_container(b"OggS" + b"\x00" * 20) == "ogg"
    assert sniff_container(b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 20) == "mp4"
    assert sniff_container(b"ID3" + b"\x00" * 20) == "mp3"
    assert sniff_container(b"\xff\xfb\x90\x00" + b"\x00" * 20) == "mp3"
    for bad in (b"MZ\x90\x00" + b"\x00" * 20, b"<html>", b"%PDF-1.7", b"", b"#!/bin/sh\n"):
        assert sniff_container(bad) is None


def test_declared_type_must_match_the_real_content():
    assert check_declared_type("audio/webm;codecs=opus", b"\x1a\x45\xdf\xa3" + b"\x00" * 20) == "webm"
    assert check_declared_type("audio/wav", wav(0.1)) == "wav"
    with pytest.raises(ValueError, match="not supported"):
        check_declared_type("application/pdf", b"%PDF-1.7")
    with pytest.raises(ValueError, match="not a recognised"):
        check_declared_type("audio/webm", b"MZ\x90\x00" + b"\x00" * 20)  # an executable renamed to audio
    with pytest.raises(ValueError, match="does not match"):
        check_declared_type("audio/webm", wav(0.1))
    with pytest.raises(ValueError, match="not supported"):
        check_declared_type(None, wav(0.1))


def test_base_type_strips_parameters():
    assert base_type("Audio/WebM; codecs=opus") == "audio/webm" and base_type(None) == ""


def test_ffprobe_output_is_parsed_defensively():
    assert parse_ffprobe_duration(json.dumps({"format": {"duration": "12.3456"}})) == 12346
    for bad in (
        "",
        "not json",
        "{}",
        json.dumps({"format": {}}),
        json.dumps({"format": {"duration": "N/A"}}),
        json.dumps({"format": {"duration": "-3"}}),
        json.dumps({"format": {"duration": "nan"}}),
        json.dumps({"format": {"duration": "inf"}}),
    ):
        assert parse_ffprobe_duration(bad) is None


# ---- ffmpeg progress ---------------------------------------------------------------------------
def test_ffmpeg_progress_uses_the_last_reported_time():
    out = "frame=0\nout_time_us=1000000\nout_time=00:00:01.000000\nprogress=continue\nout_time=00:01:02.345678\nprogress=end\n"
    assert parse_ffmpeg_progress_time(out) == 62_345


def test_ffmpeg_progress_without_a_usable_time_is_none():
    assert parse_ffmpeg_progress_time("out_time=N/A\nprogress=end\n") is None
    assert parse_ffmpeg_progress_time("") is None


def test_ffmpeg_progress_handles_hours_and_short_fractions():
    assert parse_ffmpeg_progress_time("out_time=01:00:00.5\n") == 3_600_500
