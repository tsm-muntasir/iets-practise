"""The IELTS mock test over HTTP: the clock, ownership, quota, the report, and what is never shown."""

import json

import pytest
from sqlalchemy import text

from app.core.provider_errors import ProviderTimeout, ProviderUnavailable
from app.core.scoring_labels import SCORE_LABEL
from tests.integration.helpers import API, bearer, signed_in, user_id
from tests.support.fakes import DEFAULT_ANSWER, make_wav

pytestmark = pytest.mark.db
AUDIO = make_wav(3.0)
FINISHED = ("processing", "completed", "failed", "abandoned")


# ---- helpers -----------------------------------------------------------------------------------
def evaluation_reply(
    quotes: tuple[str, str] = ("go to the market", "the people are friendly"),
    bands: tuple[float, float, float] = (6.5, 6.0, 6.0),
    issue_said: str = "because it is cheaper",
) -> str:
    def criterion(band: float) -> dict:
        return {
            "band": band,
            "summary": "Keeps going with some hesitation and simple linking.",
            "evidence": [
                {"quote": quotes[0], "comment": "A clear idea."},
                {"quote": quotes[1], "comment": "Links two ideas."},
            ],
            "confidence": "medium",
        }

    return json.dumps(
        {
            "fluency_coherence": criterion(bands[0]),
            "lexical_resource": criterion(bands[1]),
            "grammar_range_accuracy": criterion(bands[2]),
            "grammar_issues": [
                {
                    "said": issue_said,
                    "better": "because it is cheaper than the supermarket",
                    "explanation": "Say what you are comparing with.",
                }
            ],
            "vocabulary_issues": [
                {"said": "talk with them", "better": "chat with them", "explanation": "More natural."}
            ],
            "strengths": ["Friendly, clear answers."],
            "weaknesses": ["Answers stay short."],
            "priorities": [
                {
                    "title": f"Priority {i}",
                    "why": "It will lift the score.",
                    "how_to_practise": "Practise daily.",
                }
                for i in range(3)
            ],
            "model_answer": "I would like to describe a market I visit every week, and why I enjoy it.",
            "practice_assignment": "Record a two minute answer about a place you like.",
        }
    )


def put_headers(token: str, content_type: str = "audio/wav") -> dict[str, str]:
    return {**bearer(token), "Content-Type": content_type}


async def start_test(client, token, **body):
    return await client.post(f"{API}/ielts/tests", json=body, headers=bearer(token))


async def answer(client, token, test_id, seq, data=AUDIO, content_type="audio/wav"):
    return await client.put(
        f"{API}/ielts/tests/{test_id}/turns/{seq}/audio",
        content=data,
        headers=put_headers(token, content_type),
    )


async def play_to_the_end(client, token, view):
    """Answer every question, starting Part 2 speaking when asked. Returns the last view."""
    test_id = view["id"]
    for _ in range(40):
        if view["phase"] in FINISHED:
            return view
        if view["phase"] == "part2_prep":
            r = await client.post(f"{API}/ielts/tests/{test_id}/speaking/start", headers=bearer(token))
            assert r.status_code == 200, r.text
            view = r.json()
            continue
        r = await answer(client, token, test_id, view["question"]["seq"])
        assert r.status_code == 200, r.text
        view = r.json()
    raise AssertionError("the test never finished")


async def full_test(client, token, fake_llm, reply: str | None = None):
    fake_llm.script(reply or evaluation_reply())
    r = await start_test(client, token)
    assert r.status_code == 201, r.text
    view = await play_to_the_end(client, token, r.json())
    return view["id"], view


async def report(client, token, test_id):
    r = await client.get(f"{API}/ielts/tests/{test_id}/report", headers=bearer(token))
    assert r.status_code == 200, r.text
    return r.json()


async def mock_tests_used(client, token) -> int:
    r = await client.get(f"{API}/usage/allowances", headers=bearer(token))
    return next(a["used"] for a in r.json()["allowances"] if a["feature"] == "mock_tests")


async def allow_many_tests(engine, uid, n=10):
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO user_entitlement_overrides (user_id, entitlements, reason) "
                "VALUES (:u, CAST(:j AS jsonb), 'test')"
            ),
            {"u": uid, "j": json.dumps({"mock_tests_per_month": n})},
        )


async def db_value(engine, sql: str, **params):
    async with engine.connect() as conn:
        return (await conn.execute(text(sql), params)).scalar_one_or_none()


# ---- availability and start ----------------------------------------------------------------------
async def test_anonymous_users_cannot_use_the_mock_test(client):
    assert (await client.post(f"{API}/ielts/tests", json={})).status_code == 401
    assert (await client.get(f"{API}/ielts/tests")).status_code == 401
    assert (await client.get(f"{API}/ielts/status")).status_code == 401


async def test_starting_needs_a_verified_email(client, emails, engine):
    token = await signed_in(client, emails, "a@example.com")
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE users SET email_verified_at = NULL"))
    r = await start_test(client, token)
    assert r.status_code == 403 and r.json()["error"]["code"] == "email_not_verified"


async def test_status_says_what_is_missing_without_revealing_settings(client, emails, app_state):
    token = await signed_in(client, emails, "a@example.com")
    ok = (await client.get(f"{API}/ielts/status", headers=bearer(token))).json()
    assert ok["available"] is True and ok["missing"] == []
    app_state.stt = None
    app_state.storage = None
    gone = (await client.get(f"{API}/ielts/status", headers=bearer(token))).json()
    assert gone["available"] is False
    assert gone["missing"] == ["speech_recognition", "recording_storage"]


async def test_start_is_refused_when_speech_recognition_is_missing_and_nothing_is_charged(
    client, emails, app_state
):
    token = await signed_in(client, emails, "a@example.com")
    app_state.stt = None
    r = await start_test(client, token)
    assert r.status_code == 503 and r.json()["error"]["code"] == "exam_unavailable"
    assert await mock_tests_used(client, token) == 0


async def test_start_charges_one_mock_test_and_shows_only_the_first_question(client, emails, engine):
    token = await signed_in(client, emails, "a@example.com")
    r = await start_test(client, token, module="academic")
    assert r.status_code == 201
    view = r.json()
    assert view["phase"] == "part1" and view["question"]["seq"] == 1 and view["question"]["part"] == 1
    assert view["question"]["seconds_allowed"] == 60 and view["seconds_left"] <= 60
    assert view["cue_card"] is None
    assert view["progress"] == {"part1_total": 8, "part1_done": 0, "part3_total": 5, "part3_done": 0}
    assert "server_time" in view
    assert await mock_tests_used(client, token) == 1

    # Nothing about later questions has been sent, and the stored plan never appears in a response.
    plan = await db_value(engine, "SELECT plan FROM ielts_mock_tests")
    body = r.text
    assert "plan" not in view
    for item in plan["part1"][1:]:
        assert item["text"] not in body
    assert plan["cue_card"]["prompt"] not in body
    for item in plan["part3"]:
        assert item["text"] not in body


async def test_the_plan_has_eight_part1_questions_a_cue_card_and_five_part3_questions(client, emails, engine):
    token = await signed_in(client, emails, "a@example.com")
    await start_test(client, token)
    plan = await db_value(engine, "SELECT plan FROM ielts_mock_tests")
    assert len(plan["part1"]) == 8 and len({q["id"] for q in plan["part1"]}) == 8
    assert len(plan["part3"]) == 5 and plan["cue_card"]["bullet_points"]


async def test_only_one_test_can_be_active_and_the_error_names_it(client, emails, engine):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    await allow_many_tests(engine, uid)
    first = (await start_test(client, token)).json()
    second = await start_test(client, token)
    assert second.status_code == 409
    error = second.json()["error"]
    assert error["code"] == "test_in_progress" and error["details"]["test_id"] == first["id"]
    assert await mock_tests_used(client, token) == 1  # the refused start was not charged


async def test_the_allowance_is_enforced(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    first = (await start_test(client, token)).json()
    assert (
        await client.post(f"{API}/ielts/tests/{first['id']}/leave", headers=bearer(token))
    ).status_code == 200
    second = await start_test(client, token)  # the free plan has one mock test a month
    assert second.status_code == 402 and second.json()["error"]["code"] == "quota_exceeded"


# ---- the whole test ------------------------------------------------------------------------------
async def test_a_full_test_produces_a_labelled_report_with_pronunciation_not_assessed(
    client, emails, fake_llm, fake_stt, storage, engine
):
    token = await signed_in(client, emails, "a@example.com")
    test_id, last = await full_test(client, token, fake_llm)
    assert last["phase"] == "processing"
    assert len(fake_stt.calls) == 14  # 8 + 1 + 5 answers, each transcribed once
    assert fake_stt.hints[0] == "en-GB"
    # Every transcription is written to the usage log, so the cost report can see speech cost.
    stt_rows = await db_value(
        engine,
        "SELECT count(*) FROM ai_usage_logs WHERE capability = 'stt' AND feature = 'ielts_transcribe' "
        "AND status = 'ok'",
    )
    assert stt_rows == 14

    body = await report(client, token, test_id)
    assert body["status"] == "ready" and body["phase"] == "completed"
    evaluation = body["evaluation"]
    assert evaluation["is_estimate"] is True
    rep = evaluation["report"]
    assert rep["score_label"] == SCORE_LABEL
    assert rep["overall"] == {"band": 6.0, "basis": "3_of_4"}  # (6.5 + 6 + 6) / 3 = 6.17 rounds to 6.0
    assert rep["criteria"]["fluency_coherence"]["band"] == 6.5
    assert rep["criteria"]["pronunciation"]["status"] == "not_assessed"
    assert rep["criteria"]["pronunciation"]["band"] is None
    codes = [w["code"] for w in rep["warnings"]]
    assert "pronunciation_not_assessed" in codes and "not_calibrated" in codes
    assert len(rep["priorities"]) == 3
    assert evaluation["rubric_version"] and evaluation["scoring_method"] and evaluation["prompt_version"]

    turns = body["turns"]
    assert [t["seq"] for t in turns] == list(range(1, 15))
    assert all(
        t["status"] == "answered" and t["transcript"] == DEFAULT_ANSWER and t["has_audio"] for t in turns
    )
    assert await mock_tests_used(client, token) == 1  # charged once and not refunded


async def test_scores_are_stored_per_criterion_and_pronunciation_has_no_band(
    client, emails, fake_llm, engine
):
    token = await signed_in(client, emails, "a@example.com")
    await full_test(client, token, fake_llm)
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text("SELECT criterion, assessment_status, band FROM skill_scores ORDER BY criterion")
            )
        ).all()
        evaluation = (
            await conn.execute(
                text("SELECT overall_band, overall_basis, is_estimate FROM speaking_evaluations")
            )
        ).one()
    assert {r[0]: (r[1], r[2]) for r in rows}["pronunciation"] == ("not_assessed", None)
    assert len(rows) == 4 and sum(1 for r in rows if r[1] == "assessed") == 3
    assert (float(evaluation[0]), evaluation[1], evaluation[2]) == (6.0, "3_of_4", True)


async def test_the_evaluation_prompt_fences_the_transcript_and_carries_measured_signals(
    client, emails, fake_llm
):
    token = await signed_in(client, emails, "a@example.com")
    await full_test(client, token, fake_llm)
    request = fake_llm.requests[0]
    user = request.messages[0].content
    assert '<untrusted_data name="transcript">' in user
    assert "EXAMINER:" in user and "LEARNER:" in user and DEFAULT_ANSWER in user
    assert '"words_per_minute"' in user and '"answered_questions": 14' in user
    assert request.tier == "quality"


async def test_a_quote_the_learner_never_said_is_dropped_but_the_report_stands(client, emails, fake_llm):
    token = await signed_in(client, emails, "a@example.com")
    reply = json.loads(evaluation_reply())
    for name in ("fluency_coherence", "lexical_resource", "grammar_range_accuracy"):
        reply[name]["evidence"].append({"quote": "I adore the opera house", "comment": "Invented."})
    reply["grammar_issues"].append(
        {"said": "he go yesterday", "better": "he went", "explanation": "Past tense."}
    )
    test_id, _ = await full_test(client, token, fake_llm, json.dumps(reply))
    rep = (await report(client, token, test_id))["evaluation"]["report"]
    assert rep["quotes_dropped"] == 4
    for name in ("fluency_coherence", "lexical_resource", "grammar_range_accuracy"):
        assert all("opera" not in e["quote"] for e in rep["criteria"][name]["evidence"])
    assert [i["said"] for i in rep["grammar_issues"]] == ["because it is cheaper"]


async def test_unverifiable_evidence_is_retried_once_then_rejected_and_the_test_is_refunded(
    client, emails, fake_llm
):
    token = await signed_in(client, emails, "a@example.com")
    bad = evaluation_reply(quotes=("I adore the opera house", "we visited the old castle"))
    fake_llm.script(bad, bad)
    view = await play_to_the_end(client, token, (await start_test(client, token)).json())
    body = await report(client, token, view["id"])
    assert body["status"] == "failed" and body["evaluation"] is None
    assert body["error"]["code"] == "evidence_unverifiable"
    assert fake_llm.calls == 2
    assert await mock_tests_used(client, token) == 0


async def test_a_retry_that_fixes_the_quotes_is_accepted(client, emails, fake_llm):
    token = await signed_in(client, emails, "a@example.com")
    bad = evaluation_reply(quotes=("I adore the opera house", "we visited the old castle"))
    fake_llm.script(bad, evaluation_reply())
    r = await start_test(client, token)
    view = await play_to_the_end(client, token, r.json())
    body = await report(client, token, view["id"])
    assert body["status"] == "ready" and fake_llm.calls == 2
    retry_prompt = fake_llm.requests[1].messages[0].content
    assert "did not say" in retry_prompt and "opera house" in retry_prompt


async def test_a_provider_failure_refunds_the_test_and_hides_vendor_details(client, emails, fake_llm):
    token = await signed_in(client, emails, "a@example.com")
    fake_llm.script(ProviderTimeout("vendor secret detail sk-123"))
    r = await start_test(client, token)
    view = await play_to_the_end(client, token, r.json())
    body = await report(client, token, view["id"])
    assert body["status"] == "failed" and body["error"]["code"] == "provider_timeout"
    assert "sk-123" not in json.dumps(body) and "vendor secret" not in json.dumps(body)
    assert await mock_tests_used(client, token) == 0
    # The learner can try again, because the allowance came back and the failed test is no longer active.
    assert (await start_test(client, token)).status_code == 201


async def test_speech_recognition_failure_refunds_the_test(client, emails, fake_llm, fake_stt, engine):
    token = await signed_in(client, emails, "a@example.com")
    fake_stt.default = ProviderUnavailable("down")
    r = await start_test(client, token)
    view = await play_to_the_end(client, token, r.json())
    body = await report(client, token, view["id"])
    assert body["status"] == "failed" and body["error"]["code"] == "provider_unavailable"
    failed_stt = await db_value(
        engine,
        "SELECT count(*) FROM ai_usage_logs WHERE capability = 'stt' AND feature = 'ielts_transcribe' "
        "AND status = 'error'",
    )
    assert failed_stt >= 1  # a failed call is logged too
    assert fake_llm.calls == 0
    assert await mock_tests_used(client, token) == 0


async def test_too_little_speech_gives_no_score_and_does_not_refund(client, emails, fake_llm, fake_stt):
    token = await signed_in(client, emails, "a@example.com")
    fake_stt.default = "hello"
    r = await start_test(client, token)
    view = await play_to_the_end(client, token, r.json())
    body = await report(client, token, view["id"])
    assert body["status"] == "failed" and body["error"]["code"] == "too_little_speech"
    assert fake_llm.calls == 0  # no model call was spent on it
    assert await mock_tests_used(client, token) == 1


async def test_the_report_is_not_ready_while_the_test_is_running(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    body = await report(client, token, view["id"])
    assert body["status"] == "not_ready" and body["evaluation"] is None


async def test_asking_for_the_report_twice_does_not_run_the_evaluation_twice(client, emails, fake_llm, jobs):
    token = await signed_in(client, emails, "a@example.com")
    test_id, _ = await full_test(client, token, fake_llm)
    await report(client, token, test_id)
    await report(client, token, test_id)
    assert len(jobs.queued) == 1 and fake_llm.calls == 1


# ---- the clock -----------------------------------------------------------------------------------
async def test_a_question_that_runs_out_of_time_is_skipped_by_the_server(client, emails, clock):
    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    clock.advance(60 + 15 + 1)  # the answer time plus the grace period
    r = await client.get(f"{API}/ielts/tests/{view['id']}", headers=bearer(token))
    now = r.json()
    assert now["question"]["seq"] == 2 and now["progress"]["part1_done"] == 1
    assert now["seconds_left"] > 40  # the next question has its own full clock


async def test_a_late_upload_is_refused_and_an_on_time_one_inside_the_grace_period_is_accepted(
    client, emails, clock
):
    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    clock.advance(60 + 10)  # past the deadline, inside the 15 second grace
    assert (await answer(client, token, view["id"], 1)).status_code == 200

    clock.advance(60 + 15 + 1)  # question 2 runs out
    late = await answer(client, token, view["id"], 2)
    assert late.status_code == 409 and late.json()["error"]["code"] == "too_late"


async def test_a_client_that_vanishes_still_gets_a_test_that_moves_on(client, emails, clock, fake_llm):
    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    clock.advance(9 * 60)  # nine minutes of nothing: not yet idle for ten
    now = (await client.get(f"{API}/ielts/tests/{view['id']}", headers=bearer(token))).json()
    assert now["phase"] in ("part1", "part2_prep", "part2_speaking", "part3", "processing")
    clock.advance(60 * 60)
    gone = (await client.get(f"{API}/ielts/tests/{view['id']}", headers=bearer(token))).json()
    assert gone["phase"] == "abandoned"
    assert (await report(client, token, view["id"]))["status"] == "abandoned"
    assert fake_llm.calls == 0


async def test_an_abandoned_test_does_not_block_a_new_one_and_is_not_refunded(client, emails, clock, engine):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    await allow_many_tests(engine, uid)
    await start_test(client, token)
    clock.advance(60 * 60)
    again = await start_test(client, token)
    assert again.status_code == 201
    assert await mock_tests_used(client, token) == 2


async def test_leaving_ends_the_test_without_a_refund(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    left = await client.post(f"{API}/ielts/tests/{view['id']}/leave", headers=bearer(token))
    assert left.status_code == 200 and left.json()["phase"] == "abandoned"
    again = await client.post(f"{API}/ielts/tests/{view['id']}/leave", headers=bearer(token))
    assert again.status_code == 409 and again.json()["error"]["code"] == "test_finished"
    assert await mock_tests_used(client, token) == 1


async def test_the_sweep_moves_on_tests_nobody_is_watching(client, emails, clock, app_state, engine):
    from app.services.exam_service import ExamService

    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    clock.advance(60 * 60)
    async with app_state.session_factory() as db:
        service = ExamService(
            db,
            settings=app_state.settings,
            gateway=app_state.gateway,
            stt=app_state.stt,
            storage=app_state.storage,
            jobs=app_state.jobs,
            probe=app_state.probe,
            clock=clock,
        )
        result = await service.sweep()
    assert result["settled"] == 1
    assert (
        await db_value(engine, "SELECT phase FROM ielts_mock_tests WHERE id = :i", i=view["id"])
        == "abandoned"
    )


# ---- the answer itself ---------------------------------------------------------------------------
async def test_part2_flow_prep_then_speaking_then_part3(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    for _ in range(8):
        view = (await answer(client, token, view["id"], view["question"]["seq"])).json()
    assert view["phase"] == "part2_prep" and view["cue_card"]["bullet_points"]
    assert view["question"] is None and view["can_start_speaking"] and view["seconds_left"] <= 60
    answering_early = await answer(client, token, view["id"], 9)
    assert answering_early.status_code == 409  # speaking has not started

    notes = await client.patch(
        f"{API}/ielts/tests/{view['id']}/notes", json={"notes": "my town, the market"}, headers=bearer(token)
    )
    assert notes.status_code == 200 and notes.json()["notes"] == "my town, the market"

    speaking = (
        await client.post(f"{API}/ielts/tests/{view['id']}/speaking/start", headers=bearer(token))
    ).json()
    assert speaking["phase"] == "part2_speaking" and speaking["question"]["part"] == 2
    assert speaking["question"]["seconds_allowed"] == 120 and speaking["cue_card"]
    part3 = (await answer(client, token, view["id"], speaking["question"]["seq"])).json()
    assert part3["phase"] == "part3" and part3["question"]["part"] == 3 and part3["cue_card"] is None
    assert part3["notes"] is None  # the pad closes with Part 2


async def test_notes_are_limited_and_only_for_part2(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    early = await client.patch(
        f"{API}/ielts/tests/{view['id']}/notes", json={"notes": "x"}, headers=bearer(token)
    )
    assert early.status_code == 409 and early.json()["error"]["code"] == "wrong_phase"
    for _ in range(8):
        view = (await answer(client, token, view["id"], view["question"]["seq"])).json()
    long = await client.patch(
        f"{API}/ielts/tests/{view['id']}/notes", json={"notes": "x" * 2001}, headers=bearer(token)
    )
    assert long.status_code == 422


async def test_answers_are_checked_before_they_are_stored(client, emails, storage, tmp_path):
    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    tid = view["id"]

    wrong_turn = await answer(client, token, tid, 5)
    assert wrong_turn.status_code == 409 and wrong_turn.json()["error"]["code"] == "wrong_turn"
    assert (await answer(client, token, tid, 1, data=b"")).json()["error"]["code"] == "audio_empty"
    not_audio = await answer(
        client, token, tid, 1, data=b"hello this is not audio at all", content_type="audio/wav"
    )
    assert not_audio.status_code == 415 and not_audio.json()["error"]["code"] == "audio_invalid"
    unsupported = await answer(client, token, tid, 1, content_type="application/pdf")
    assert unsupported.status_code == 415
    mislabelled = await answer(client, token, tid, 1, data=AUDIO, content_type="audio/webm")
    assert mislabelled.status_code == 415  # the bytes are WAV, the label says WebM
    short = await answer(client, token, tid, 1, data=make_wav(0.2))
    assert short.status_code == 422 and short.json()["error"]["code"] == "audio_too_short"
    long = await answer(client, token, tid, 1, data=make_wav(100.0, rate=8000))
    assert long.status_code == 422 and long.json()["error"]["code"] == "audio_too_long"
    assert not any((tmp_path / "recordings").rglob("*.wav"))  # nothing rejected was kept


async def test_an_oversized_upload_is_refused(client, emails, app_state):
    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    app_state.settings.max_audio_bytes = 1000
    r = await answer(client, token, view["id"], 1)
    assert r.status_code == 413 and r.json()["error"]["code"] == "audio_too_large"


async def test_a_question_cannot_be_answered_twice(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    assert (await answer(client, token, view["id"], 1)).status_code == 200
    again = await answer(client, token, view["id"], 1)
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_answered"


async def test_storage_failure_changes_nothing_and_lets_the_learner_retry(
    client, emails, storage, monkeypatch
):
    from app.storage.interfaces import StorageError

    token = await signed_in(client, emails, "a@example.com")
    view = (await start_test(client, token)).json()
    original = storage.put

    async def broken(*args, **kwargs):
        raise StorageError("disk full")

    monkeypatch.setattr(storage, "put", broken)
    failed = await answer(client, token, view["id"], 1)
    assert failed.status_code == 503
    assert (await client.get(f"{API}/ielts/tests/{view['id']}", headers=bearer(token))).json()["question"][
        "seq"
    ] == 1
    monkeypatch.setattr(storage, "put", original)
    assert (await answer(client, token, view["id"], 1)).status_code == 200


# ---- ownership -----------------------------------------------------------------------------------
async def test_another_learner_cannot_read_change_or_hear_a_test(client, make_client, emails, fake_llm):
    token_a = await signed_in(client, emails, "a@example.com")
    test_id, _ = await full_test(client, token_a, fake_llm)
    other = make_client()
    token_b = await signed_in(other, emails, "b@example.com")
    h = bearer(token_b)
    for method, path, kwargs in (
        ("get", f"/ielts/tests/{test_id}", {}),
        ("get", f"/ielts/tests/{test_id}/report", {}),
        ("get", f"/ielts/tests/{test_id}/turns/1/audio", {}),
        ("delete", f"/ielts/tests/{test_id}/turns/1/audio", {}),
        ("post", f"/ielts/tests/{test_id}/leave", {}),
        ("post", f"/ielts/tests/{test_id}/speaking/start", {}),
        ("patch", f"/ielts/tests/{test_id}/notes", {"json": {"notes": "x"}}),
    ):
        r = await getattr(other, method)(f"{API}{path}", headers=h, **kwargs)
        assert r.status_code == 404, (method, path, r.status_code)
    put = await other.put(
        f"{API}/ielts/tests/{test_id}/turns/1/audio", content=AUDIO, headers=put_headers(token_b)
    )
    assert put.status_code == 404
    assert (await other.get(f"{API}/ielts/tests", headers=h)).json() == {"tests": []}
    # The same answer for a test that does not exist, so ids cannot be probed.
    missing = await other.get(f"{API}/ielts/tests/00000000-0000-4000-8000-000000000000", headers=h)
    assert missing.status_code == 404


# ---- recordings ----------------------------------------------------------------------------------
async def test_the_owner_can_play_back_a_recording_and_it_is_not_cached(client, emails, fake_llm):
    token = await signed_in(client, emails, "a@example.com")
    test_id, _ = await full_test(client, token, fake_llm)
    r = await client.get(f"{API}/ielts/tests/{test_id}/turns/1/audio", headers=bearer(token))
    assert r.status_code == 200 and r.content == AUDIO
    assert r.headers["content-type"] == "audio/wav" and "no-store" in r.headers["cache-control"]


async def test_deleting_one_recording_removes_the_file_and_keeps_the_transcript(
    client, emails, fake_llm, tmp_path
):
    token = await signed_in(client, emails, "a@example.com")
    test_id, _ = await full_test(client, token, fake_llm)
    folder = tmp_path / "recordings"
    before = len(list(folder.rglob("*.wav")))
    assert (
        await client.delete(f"{API}/ielts/tests/{test_id}/turns/1/audio", headers=bearer(token))
    ).status_code == 204
    assert len(list(folder.rglob("*.wav"))) == before - 1
    gone = await client.get(f"{API}/ielts/tests/{test_id}/turns/1/audio", headers=bearer(token))
    assert gone.status_code == 404 and gone.json()["error"]["code"] == "recording_deleted"
    first = (await report(client, token, test_id))["turns"][0]
    assert first["has_audio"] is False and first["transcript"] == DEFAULT_ANSWER


async def test_a_retention_of_zero_days_deletes_the_audio_once_the_report_is_made(
    client, emails, fake_llm, engine, tmp_path
):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO user_preferences (user_id, recording_retention_days) VALUES (:u, 0) "
                "ON CONFLICT (user_id) DO UPDATE SET recording_retention_days = 0"
            ),
            {"u": uid},
        )
    test_id, _ = await full_test(client, token, fake_llm)
    body = await report(client, token, test_id)
    assert body["status"] == "ready" and not any(t["has_audio"] for t in body["turns"])
    assert not list((tmp_path / "recordings").rglob("*.wav"))


async def test_expired_recordings_are_deleted_but_audio_still_needed_is_kept(
    client, emails, fake_llm, engine, storage, clock, app_state, jobs
):
    from app.services.retention import purge_expired_recordings

    token = await signed_in(client, emails, "a@example.com")
    jobs.runner = None  # leave the report unmade, so the audio is still needed
    fake_llm.script(evaluation_reply())
    view = await play_to_the_end(client, token, (await start_test(client, token)).json())
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE speaking_recordings SET retention_expires_at = now() - interval '1 day'")
        )
    result = await purge_expired_recordings(app_state.session_factory, storage)
    assert result["recordings_deleted"] == 0  # still waiting for its report

    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE ielts_mock_tests SET phase = 'completed', report_status = 'ready' WHERE id = :i"),
            {"i": view["id"]},
        )
    result = await purge_expired_recordings(app_state.session_factory, storage)
    assert result["recordings_deleted"] == 14
    assert await db_value(engine, "SELECT count(*) FROM speaking_recordings WHERE deleted_at IS NULL") == 0


# ---- the sweep also repairs lost jobs --------------------------------------------------------------
async def test_a_report_that_was_never_queued_is_queued_again_by_the_sweep(
    client, emails, clock, app_state, engine, jobs, fake_llm
):
    from app.services.exam_service import ExamService

    token = await signed_in(client, emails, "a@example.com")
    jobs.runner = None
    view = await play_to_the_end(client, token, (await start_test(client, token)).json())
    assert len(jobs.queued) == 1
    clock.advance(5 * 60)
    async with app_state.session_factory() as db:
        service = ExamService(
            db,
            settings=app_state.settings,
            gateway=app_state.gateway,
            stt=app_state.stt,
            storage=app_state.storage,
            jobs=jobs,
            probe=app_state.probe,
            clock=clock,
        )
        result = await service.sweep()
    assert result["requeued"] == 1 and jobs.queued == [jobs.queued[0], jobs.queued[0]]
    assert str(jobs.queued[0]) == view["id"]


# ---- account deletion and export -----------------------------------------------------------------
async def test_deleting_an_account_removes_its_recordings_first(
    client, emails, fake_llm, engine, storage, tmp_path
):
    from datetime import UTC, datetime, timedelta

    from app.services.account_service import purge_due_deletions

    token = await signed_in(client, emails, "a@example.com")
    await full_test(client, token, fake_llm)
    uid = await user_id(engine, "a@example.com")
    assert list((tmp_path / "recordings").rglob("*.wav"))
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE users SET status = 'pending_deletion', deletion_scheduled_at = now() - interval '1 hour' WHERE id = :u"
            ),
            {"u": uid},
        )
    from app.storage.interfaces import StorageError

    class Broken:
        name = "broken"

        async def delete(self, key: str) -> None:
            raise StorageError("down")

    from sqlalchemy.ext.asyncio import async_sessionmaker

    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as db:
        assert await purge_due_deletions(db, datetime.now(UTC) + timedelta(days=1), Broken()) == 0
        assert await purge_due_deletions(db, datetime.now(UTC) + timedelta(days=1), None) == 0
    assert await db_value(engine, "SELECT count(*) FROM users WHERE id = :u", u=uid) == 1  # nothing lost

    async with factory() as db:
        assert await purge_due_deletions(db, datetime.now(UTC) + timedelta(days=1), storage) == 1
    assert not list((tmp_path / "recordings").rglob("*.wav"))
    assert await db_value(engine, "SELECT count(*) FROM ielts_mock_tests") == 0
    assert await db_value(engine, "SELECT count(*) FROM transcripts") == 0


async def test_the_data_export_includes_mock_tests_but_says_audio_files_are_not_in_it(
    client, emails, fake_llm
):
    token = await signed_in(client, emails, "a@example.com")
    await full_test(client, token, fake_llm)
    r = await client.post(
        f"{API}/users/me/export", headers={**bearer(token), "X-Requested-With": "XMLHttpRequest"}
    )
    assert r.status_code == 200, r.text
    data = r.json()
    test = data["ielts_mock_tests"][0]
    assert len(test["questions_and_answers"]) == 14 and test["questions_and_answers"][0]["transcript"]
    assert test["evaluation"]["is_estimate"] is True
    assert any("audio files" in item for item in data["not_included_yet"])


async def test_history_lists_tests_with_the_label_only_when_there_is_a_score(
    client, emails, fake_llm, engine
):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    await allow_many_tests(engine, uid)
    first, _ = await full_test(client, token, fake_llm)
    second = (await start_test(client, token)).json()["id"]
    tests = (await client.get(f"{API}/ielts/tests", headers=bearer(token))).json()["tests"]
    by_id = {t["id"]: t for t in tests}
    assert by_id[first]["overall_band"] == 6.0 and by_id[first]["score_label"] == SCORE_LABEL
    assert by_id[second]["overall_band"] is None and by_id[second]["score_label"] is None


async def test_questions_are_not_repeated_across_a_learners_tests_while_fresh_ones_exist(
    client, emails, fake_llm, engine
):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    await allow_many_tests(engine, uid)
    seen_questions: set[str] = set()
    seen_cards: list[str] = []
    for _ in range(3):
        test_id, _ = await full_test(client, token, fake_llm)
        async with engine.connect() as conn:
            ids = {
                r[0]
                for r in await conn.execute(
                    text("SELECT question_id::text FROM ielts_test_turns WHERE test_id = :t AND part = 1"),
                    {"t": test_id},
                )
            }
            card = (
                await conn.execute(
                    text("SELECT cue_card_id::text FROM ielts_mock_tests WHERE id = :t"), {"t": test_id}
                )
            ).scalar_one()
        assert len(ids) == 8 and not (ids & seen_questions)
        assert card not in seen_cards
        seen_questions |= ids
        seen_cards.append(card)
