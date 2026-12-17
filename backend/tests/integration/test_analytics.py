"""Progress analytics over HTTP, on fixed fixtures, plus a few real flows."""

import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.core.scoring_labels import SCORE_LABEL
from tests.integration.helpers import API, bearer, signed_in, user_id
from tests.integration.test_ielts_exam import full_test
from tests.integration.test_tutor import begin as begin_tutor
from tests.integration.test_tutor import override

pytestmark = pytest.mark.db
NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)  # a Thursday


def auth(token: str) -> dict[str, str]:
    return bearer(token)


async def get(client, token, path, **params):
    r = await client.get(f"{API}/analytics{path}", params=params, headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()


async def setup(client, emails, engine, clock, email="a@example.com", unlimited=True):
    """A signed-in learner whose clock is fixed, and whose plan shows all their history unless told otherwise."""
    clock.now = NOW
    token = await signed_in(client, emails, email)
    uid = await user_id(engine, email)
    if unlimited:
        await override(engine, uid, history_days=None)
    return token, uid


async def seed_session(engine, uid, kind, started, *, speaking=0, duration=None, status="completed"):
    sid = uuid.uuid4()
    ended = started + timedelta(seconds=duration or speaking or 60)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO practice_sessions (id, user_id, kind, status, started_at, ended_at, duration_seconds, speaking_seconds) "
                "VALUES (:i, :u, :k, :s, :st, :en, :d, :sp)"
            ),
            {
                "i": sid,
                "u": uid,
                "k": kind,
                "s": status,
                "st": started,
                "en": ended,
                "d": duration or speaking or 60,
                "sp": speaking,
            },
        )
    return sid


async def seed_activity(engine, uid, day, kind="tutor"):
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO practice_activity (user_id, day, kind, count) VALUES (:u, :d, :k, 1) ON CONFLICT DO NOTHING"
            ),
            {"u": uid, "d": day, "k": kind},
        )


async def seed_mock(
    engine,
    uid,
    at,
    overall,
    bands=(6.0, 6.0, 6.0),
    *,
    rubric="r1",
    method="m1",
    wpm=120.0,
    fillers=2.0,
    words=400,
    speaking=600,
):
    """A finished mock test with a ready report, as the evaluation job leaves it."""
    sid = await seed_session(engine, uid, "ielts_mock", at, speaking=speaking, duration=900)
    test_id, eval_id = uuid.uuid4(), uuid.uuid4()
    names = ("fluency_coherence", "lexical_resource", "grammar_range_accuracy")
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO ielts_mock_tests (id, user_id, session_id, module, accent, phase, last_activity_at, plan, config, "
                "report_status, started_at) VALUES (:t, :u, :s, 'academic', 'en-GB', 'completed', :at, '{}', '{}', 'ready', :at)"
            ),
            {"t": test_id, "u": uid, "s": sid, "at": at},
        )
        await conn.execute(
            text(
                "INSERT INTO speaking_evaluations (id, user_id, session_id, test_id, kind, status, rubric_version, scoring_method, "
                "prompt_version, provider, model, overall_band, overall_basis, is_estimate, report, signals, created_at) "
                "VALUES (:e, :u, :s, :t, 'ielts_mock', 'ready', :r, :m, 'p@v1', 'fake', 'fake', :o, '3_of_4', true, '{}', "
                "CAST(:sig AS jsonb), :at)"
            ),
            {
                "e": eval_id,
                "u": uid,
                "s": sid,
                "t": test_id,
                "r": rubric,
                "m": method,
                "o": overall,
                "at": at,
                "sig": json.dumps(
                    {
                        "word_count": words,
                        "fluency": {"words_per_minute": wpm, "fillers_per_100_words": fillers},
                    }
                ),
            },
        )
        for name, band in zip(names, bands, strict=True):
            await conn.execute(
                text(
                    "INSERT INTO skill_scores (evaluation_id, user_id, criterion, assessment_status, band, method, rubric_version, scoring_method) "
                    "VALUES (:e, :u, :c, 'assessed', :b, 'x', :r, :m)"
                ),
                {"e": eval_id, "u": uid, "c": name, "b": band, "r": rubric, "m": method},
            )
        await conn.execute(
            text(
                "INSERT INTO skill_scores (evaluation_id, user_id, criterion, assessment_status, band, method, rubric_version, scoring_method) "
                "VALUES (:e, :u, 'pronunciation', 'not_assessed', NULL, 'none', :r, :m)"
            ),
            {"e": eval_id, "u": uid, "r": rubric, "m": method},
        )
    return str(test_id)


# ---- basics ---------------------------------------------------------------------------------------
async def test_anonymous_users_are_refused(client):
    for path in ("overview", "progress", "report/weekly", "report/monthly", "history"):
        assert (await client.get(f"{API}/analytics/{path}")).status_code == 401


async def test_a_new_learner_sees_zeros_and_no_invented_estimates(client, emails, engine, clock):
    token, _ = await setup(client, emails, engine, clock)
    body = await get(client, token, "/overview")
    assert body["measured"]["sessions"] == 0 and body["measured"]["speaking_minutes"] == 0
    assert body["measured"]["streak"]["current"] == 0
    est = body["estimated"]
    assert est["latest_overall"] is None and est["criteria"] == {} and est["progress_to_target"] is None
    assert est["mock_tests_scored"] == 0 and est["score_label"] == SCORE_LABEL
    assert [r["kind"] for r in body["recommendations"]] == ["start"]

    progress = await get(client, token, "/progress", weeks=4)
    assert len(progress["weeks"]) == 4 and progress["estimated"]["series"] == []
    assert (
        progress["measured"]["speaking_minutes"] == [0.0] * 4 and progress["measured"]["mock_signals"] == []
    )
    assert (await get(client, token, "/history"))["items"] == []


# ---- estimated bands: the comparability rule ----------------------------------------------------
async def test_scores_from_one_method_form_one_series_and_progress_to_the_target_uses_it(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE user_profiles SET target_band = 7.0"))
    await seed_mock(engine, uid, NOW - timedelta(days=14), 5.5, (5.5, 5.5, 5.5))
    await seed_mock(engine, uid, NOW - timedelta(days=7), 6.0, (6.0, 6.0, 6.0))
    await seed_mock(engine, uid, NOW - timedelta(days=1), 6.5, (7.0, 6.0, 6.5))

    overview = await get(client, token, "/overview")
    est = overview["estimated"]
    assert est["latest_overall"] == 6.5 and est["target_band"] == 7.0 and est["series_count"] == 1
    assert est["criteria"] == {
        "fluency_coherence": 7.0,
        "lexical_resource": 6.0,
        "grammar_range_accuracy": 6.5,
    }
    assert est["progress_to_target"] == pytest.approx((6.5 - 5.5) / (7.0 - 5.5))

    series = (await get(client, token, "/progress"))["estimated"]["series"]
    assert len(series) == 1 and [p["overall"] for p in series[0]["points"]] == [5.5, 6.0, 6.5]
    assert "pronunciation" not in series[0]["points"][0]["criteria"]  # not assessed means no band


async def test_the_series_is_cut_where_the_scoring_method_changes_and_progress_restarts(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE user_profiles SET target_band = 8.0"))
    await seed_mock(engine, uid, NOW - timedelta(days=30), 5.0, (5.0, 5.0, 5.0), method="m1")
    await seed_mock(engine, uid, NOW - timedelta(days=20), 5.5, (5.5, 5.5, 5.5), method="m1")
    await seed_mock(
        engine, uid, NOW - timedelta(days=10), 7.0, (7.0, 7.0, 7.0), method="m2"
    )  # a jump from the method
    await seed_mock(engine, uid, NOW - timedelta(days=2), 7.5, (7.5, 7.5, 7.5), method="m2")

    series = (await get(client, token, "/progress"))["estimated"]["series"]
    assert [(s["scoring_method"], len(s["points"])) for s in series] == [("m1", 2), ("m2", 2)]
    est = (await get(client, token, "/overview"))["estimated"]
    assert est["series_count"] == 2 and est["latest_overall"] == 7.5 and est["scoring_method"] == "m2"
    # Only the newest method counts: 7.0 to 7.5 towards 8.0, and not 5.0 to 7.5.
    assert est["progress_to_target"] == pytest.approx(0.5)


async def test_a_change_of_rubric_version_alone_also_cuts_the_series(client, emails, engine, clock):
    token, uid = await setup(client, emails, engine, clock)
    await seed_mock(engine, uid, NOW - timedelta(days=9), 6.0, rubric="r1")
    await seed_mock(engine, uid, NOW - timedelta(days=3), 6.0, rubric="r2")
    assert len((await get(client, token, "/progress"))["estimated"]["series"]) == 2


async def test_estimated_and_measured_values_live_in_separate_sections(client, emails, engine, clock):
    token, uid = await setup(client, emails, engine, clock)
    await seed_mock(engine, uid, NOW - timedelta(days=1), 6.0, wpm=131.5, fillers=1.2, words=412)
    progress = await get(client, token, "/progress")
    assert "overall" not in json.dumps(progress["measured"])  # no band hides among the measured numbers
    assert progress["measured"]["mock_signals"][0]["words_per_minute"] == 131.5
    assert progress["estimated"]["score_label"] == SCORE_LABEL


# ---- measured series ------------------------------------------------------------------------------------
async def test_weekly_series_add_up_minutes_sessions_and_days_in_the_learners_weeks(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock)
    # Weeks start on Monday. This Thursday is in the week of 14 December.
    await seed_session(engine, uid, "tutor", NOW - timedelta(days=1), speaking=600)  # Wed 16 Dec
    await seed_session(engine, uid, "tutor", NOW - timedelta(days=3), speaking=300)  # Mon 14 Dec
    await seed_session(
        engine, uid, "tutor", NOW - timedelta(days=8), speaking=1200
    )  # Wed 9 Dec, the week before
    for d in (NOW - timedelta(days=1), NOW - timedelta(days=3), NOW - timedelta(days=8)):
        await seed_activity(engine, uid, d.date())
    body = await get(client, token, "/progress", weeks=3)
    assert body["weeks"] == ["2026-11-30", "2026-12-07", "2026-12-14"]
    assert body["measured"]["speaking_minutes"] == [0.0, 20.0, 15.0]
    assert body["measured"]["practice_days"] == [0.0, 1.0, 2.0]
    assert body["measured"]["tutor_conversations"] == [0.0, 1.0, 2.0]
    assert body["measured"]["mock_tests"] == [0.0, 0.0, 0.0]


async def test_sessions_still_running_are_not_counted(client, emails, engine, clock):
    token, uid = await setup(client, emails, engine, clock)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO practice_sessions (user_id, kind, status, started_at) VALUES (:u, 'tutor', 'active', :at)"
            ),
            {"u": uid, "at": NOW},
        )
    assert (await get(client, token, "/overview"))["measured"]["sessions"] == 0


async def test_a_learners_time_zone_decides_which_week_a_session_falls_in(client, emails, engine, clock):
    token, uid = await setup(client, emails, engine, clock)
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE user_profiles SET timezone = 'Asia/Dhaka'"))
    # Sunday 13 December 20:00 UTC is already Monday 14 December 02:00 in Bangladesh.
    await seed_session(engine, uid, "tutor", datetime(2026, 12, 13, 20, 0, tzinfo=UTC), speaking=600)
    body = await get(client, token, "/progress", weeks=2)
    assert body["weeks"] == ["2026-12-07", "2026-12-14"] and body["measured"]["speaking_minutes"] == [
        0.0,
        10.0,
    ]


async def test_the_vocabulary_series_counts_what_is_in_the_notebook_and_mistakes_by_week(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock)
    async with engine.begin() as conn:
        for i, at in enumerate((NOW - timedelta(days=30), NOW - timedelta(days=8), NOW - timedelta(days=1))):
            await conn.execute(
                text(
                    "INSERT INTO user_vocabulary (user_id, word, word_key, due_at, created_at) VALUES (:u, :w, :w, :at, :at)"
                ),
                {"u": uid, "w": f"word{i}", "at": at},
            )
        await conn.execute(
            text(
                "INSERT INTO grammar_errors (user_id, category, said, said_key, better, explanation, source, source_id, created_at) "
                "VALUES (:u, 'article', 'a', 'a', 'b', 'c', 'tutor', 's1', :at)"
            ),
            {"u": uid, "at": NOW - timedelta(days=2)},
        )
    body = await get(client, token, "/progress", weeks=3)
    assert body["measured"]["words_added"] == [0.0, 1.0, 1.0]
    assert body["measured"]["words_in_notebook"] == [
        1.0,
        2.0,
        3.0,
    ]  # the word from a month ago is the starting count
    assert body["measured"]["mistakes"] == [0.0, 0.0, 1.0]


# ---- reports ----------------------------------------------------------------------------------------------
async def test_the_weekly_report_compares_with_the_week_before(client, emails, engine, clock):
    token, uid = await setup(client, emails, engine, clock)
    await seed_session(engine, uid, "tutor", NOW - timedelta(days=1), speaking=1200)  # this week
    await seed_session(engine, uid, "tutor", NOW - timedelta(days=9), speaking=600)  # last week
    await seed_activity(engine, uid, (NOW - timedelta(days=1)).date())
    await seed_mock(engine, uid, NOW - timedelta(days=2), 6.5)
    body = await get(client, token, "/report/weekly")
    assert (body["start"], body["end"]) == ("2026-12-14", "2026-12-20")
    assert (body["previous_start"], body["previous_end"]) == ("2026-12-07", "2026-12-13")
    cur, prev = body["measured"]["current"], body["measured"]["previous"]
    assert (
        cur["speaking_minutes"] == 30.0
        and cur["sessions"] == 2
        and cur["mock_tests"] == 1
        and cur["tutor_conversations"] == 1
    )
    assert prev["speaking_minutes"] == 10.0 and prev["sessions"] == 1
    assert body["measured"]["change"]["speaking_minutes"] == 20.0
    assert [m["overall"] for m in body["estimated"]["mock_tests"]] == [6.5] and body["estimated"][
        "score_label"
    ] == SCORE_LABEL


async def test_a_weekly_report_can_be_asked_for_any_day_of_the_week_and_a_week_with_nothing_is_all_zeros(
    client, emails, engine, clock
):
    token, _ = await setup(client, emails, engine, clock)
    body = await get(client, token, "/report/weekly", week="2026-12-02")  # a Wednesday
    assert body["start"] == "2026-11-30" and body["end"] == "2026-12-06"
    assert body["measured"]["current"]["sessions"] == 0 and body["measured"]["top_mistake"] is None
    assert body["estimated"]["mock_tests"] == []


async def test_the_monthly_report_covers_a_calendar_month_and_names_the_top_mistake(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock)
    await seed_session(engine, uid, "tutor", datetime(2026, 11, 5, 9, 0, tzinfo=UTC), speaking=600)
    await seed_session(engine, uid, "tutor", datetime(2026, 12, 5, 9, 0, tzinfo=UTC), speaking=900)
    async with engine.begin() as conn:
        for i, cat in enumerate(("tense", "tense", "article")):
            await conn.execute(
                text(
                    "INSERT INTO grammar_errors (user_id, category, said, said_key, better, explanation, source, source_id, created_at) "
                    "VALUES (:u, :c, :s, :s, 'b', 'c', 'tutor', :sid, :at)"
                ),
                {
                    "u": uid,
                    "c": cat,
                    "s": f"said {i}",
                    "sid": f"x{i}",
                    "at": datetime(2026, 12, 6 + i, 9, 0, tzinfo=UTC),
                },
            )
    body = await get(client, token, "/report/monthly", month="2026-12")
    assert (body["start"], body["end"]) == ("2026-12-01", "2026-12-31")
    assert (body["previous_start"], body["previous_end"]) == ("2026-11-01", "2026-11-30")
    assert (
        body["measured"]["current"]["speaking_minutes"] == 15.0
        and body["measured"]["previous"]["speaking_minutes"] == 10.0
    )
    assert body["measured"]["top_mistake"] == {"category": "tense", "label": "Verb tenses", "count": 2}
    january = await get(client, token, "/report/monthly", month="2026-01")
    assert january["previous_start"] == "2025-12-01"  # January looks back across the year


async def test_a_bad_month_is_refused(client, emails, engine, clock):
    token, _ = await setup(client, emails, engine, clock)
    for bad in ("2026-13", "december", "2026-1"):
        r = await client.get(f"{API}/analytics/report/monthly", params={"month": bad}, headers=auth(token))
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_month"


# ---- history ----------------------------------------------------------------------------------------------------
async def test_history_lists_every_session_newest_first_with_what_each_produced(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock)
    test_id = await seed_mock(engine, uid, NOW - timedelta(days=5), 6.5)
    tutor_sid = await seed_session(engine, uid, "tutor", NOW - timedelta(days=2), speaking=300)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO tutor_sessions (user_id, session_id, mode, topic, level, feedback_mode, accent, status, last_activity_at, report_status) "
                "VALUES (:u, :s, 'debate', 'remote work', 'B1', 'natural', 'en-GB', 'ended', :at, 'ready')"
            ),
            {"u": uid, "s": tutor_sid, "at": NOW},
        )
    body = await get(client, token, "/history")
    assert body["total"] == 2 and body["score_label"] == SCORE_LABEL
    first, second = body["items"]
    assert (first["kind"], first["mode"], first["topic"]) == ("tutor", "debate", "remote work")
    assert first["estimated_band"] is None and first["tutor_session_id"]
    assert (second["kind"], second["test_id"], second["estimated_band"], second["band_basis"]) == (
        "ielts_mock",
        test_id,
        6.5,
        "3_of_4",
    )
    only_tests = await get(client, token, "/history", kind="ielts_mock")
    assert [i["kind"] for i in only_tests["items"]] == ["ielts_mock"]
    paged = await get(client, token, "/history", limit=1, offset=1)
    assert paged["total"] == 2 and [i["kind"] for i in paged["items"]] == ["ielts_mock"]


async def test_one_learner_never_sees_anothers_history_or_scores(client, make_client, emails, engine, clock):
    token, uid = await setup(client, emails, engine, clock)
    await seed_mock(engine, uid, NOW - timedelta(days=1), 6.0)
    other = make_client()
    other_token = await signed_in(other, emails, "b@example.com")
    await override(engine, await user_id(engine, "b@example.com"), history_days=None)
    assert (await get(other, other_token, "/history"))["items"] == []
    assert (await get(other, other_token, "/overview"))["estimated"]["mock_tests_scored"] == 0
    assert (await get(other, other_token, "/progress"))["estimated"]["series"] == []


# ---- the plan's history window ---------------------------------------------------------------------------------------
async def test_a_plan_with_seven_days_of_history_hides_older_sessions_everywhere(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock, unlimited=False)  # the Free plan: 7 days
    await seed_session(engine, uid, "tutor", NOW - timedelta(days=20), speaking=600)
    await seed_session(engine, uid, "tutor", NOW - timedelta(days=2), speaking=300)
    await seed_mock(engine, uid, NOW - timedelta(days=15), 6.0)
    overview = await get(client, token, "/overview")
    assert overview["history_days"] == 7 and overview["measured"]["sessions"] == 1
    assert overview["measured"]["speaking_minutes"] == 5.0 and overview["estimated"]["mock_tests_scored"] == 0
    history = await get(client, token, "/history")
    assert history["history_days"] == 7 and history["total"] == 1
    progress = await get(client, token, "/progress", weeks=12)
    assert (
        progress["window_start"] == "2026-12-11"
        and len(progress["weeks"]) <= 2
        and progress["estimated"]["series"] == []
    )
    report = await get(client, token, "/report/weekly", week="2026-12-02")
    assert report["partial_by_plan"] is True and report["measured"]["current"]["sessions"] == 0


async def test_raising_the_limit_shows_the_older_history_again_because_nothing_was_deleted(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock, unlimited=False)
    await seed_session(engine, uid, "tutor", NOW - timedelta(days=20), speaking=600)
    assert (await get(client, token, "/history"))["total"] == 0
    await override(engine, uid, history_days=None)
    assert (await get(client, token, "/history"))["total"] == 1


# ---- comparing attempts --------------------------------------------------------------------------------------------------
async def test_two_attempts_scored_the_same_way_are_compared_band_by_band_and_by_measured_signals(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock)
    a = await seed_mock(
        engine, uid, NOW - timedelta(days=10), 5.5, (5.5, 5.0, 6.0), wpm=100.0, fillers=4.0, words=300
    )
    b = await seed_mock(
        engine, uid, NOW - timedelta(days=1), 6.5, (6.5, 6.0, 6.5), wpm=118.5, fillers=2.5, words=420
    )
    for first, second in ((a, b), (b, a)):  # the order asked for does not matter
        body = await get(client, token, "/compare", first=first, second=second)
        assert body["older"]["id"] == a and body["newer"]["id"] == b and body["score_label"] == SCORE_LABEL
        assert body["estimated"]["comparable"] is True and body["estimated"]["overall_change"] == 1.0
        assert body["estimated"]["criteria_change"] == {
            "fluency_coherence": 1.0,
            "lexical_resource": 1.0,
            "grammar_range_accuracy": 0.5,
        }
        assert body["measured_change"] == {
            "words_per_minute": 18.5,
            "fillers_per_100_words": -1.5,
            "word_count": 120.0,
        }


async def test_attempts_scored_by_different_methods_are_not_compared_but_measured_changes_still_show(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock)
    a = await seed_mock(engine, uid, NOW - timedelta(days=10), 5.5, method="m1", wpm=100.0)
    b = await seed_mock(engine, uid, NOW - timedelta(days=1), 7.0, method="m2", wpm=110.0)
    est = (await get(client, token, "/compare", first=a, second=b))["estimated"]
    assert est["comparable"] is False and est["overall_change"] is None and est["criteria_change"] == {}
    assert "different versions" in est["reason"]
    body = await get(client, token, "/compare", first=a, second=b)
    assert body["measured_change"]["words_per_minute"] == 10.0


async def test_compare_refuses_the_same_test_unknown_tests_and_other_learners_tests(
    client, make_client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock)
    a = await seed_mock(engine, uid, NOW - timedelta(days=10), 5.5)
    b = await seed_mock(engine, uid, NOW - timedelta(days=1), 6.0)
    url = f"{API}/analytics/compare"
    same = await client.get(url, params={"first": a, "second": a}, headers=auth(token))
    assert same.status_code == 422 and same.json()["error"]["code"] == "same_test"
    unknown = await client.get(url, params={"first": a, "second": str(uuid.uuid4())}, headers=auth(token))
    assert unknown.status_code == 404
    other = make_client()
    other_token = await signed_in(other, emails, "b@example.com")
    stolen = await other.get(url, params={"first": a, "second": b}, headers=auth(other_token))
    assert stolen.status_code == 404 and stolen.json()["error"]["code"] == "test_not_found"


async def test_comparing_a_test_older_than_the_plans_history_is_refused_with_the_reason(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock, unlimited=False)
    old = await seed_mock(engine, uid, NOW - timedelta(days=30), 5.5)
    new = await seed_mock(engine, uid, NOW - timedelta(days=1), 6.0)
    r = await client.get(
        f"{API}/analytics/compare", params={"first": old, "second": new}, headers=auth(token)
    )
    assert r.status_code == 403 and r.json()["error"]["code"] == "history_limited"


# ---- recommendations and real flows ---------------------------------------------------------------------------------------------
async def test_recommendations_name_the_weakest_criterion_and_the_fact_behind_each(
    client, emails, engine, clock
):
    token, uid = await setup(client, emails, engine, clock)
    await seed_mock(engine, uid, NOW - timedelta(days=1), 6.0, (6.5, 5.0, 6.5))
    await seed_activity(engine, uid, (NOW - timedelta(days=5)).date())
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO user_vocabulary (user_id, word, word_key, due_at) VALUES (:u, 'a', 'a', :at)"),
            {"u": uid, "at": NOW - timedelta(days=1)},
        )
    recs = (await get(client, token, "/overview"))["recommendations"]
    by_kind = {r["kind"]: r for r in recs}
    assert by_kind["criterion"]["path"] == "/app/vocabulary" and by_kind["criterion"]["estimated"] is True
    assert "5.0" in by_kind["criterion"]["reason"]
    assert "5 days ago" in by_kind["return"]["reason"] and "1 word is due" in by_kind["vocabulary"]["reason"]
    assert all(r["reason"] for r in recs)


async def test_a_real_mock_test_and_a_real_tutor_conversation_show_up_in_the_analytics(
    client, emails, fake_llm, engine
):
    token = await signed_in(client, emails, "a@example.com")
    await override(engine, await user_id(engine, "a@example.com"), history_days=None)
    await full_test(client, token, fake_llm)
    body = await get(client, token, "/overview")
    assert body["measured"]["mock_tests"] == 1 and body["measured"]["practice_days"] == 1
    assert body["estimated"]["latest_overall"] == 6.0 and body["estimated"]["mock_tests_scored"] == 1
    assert body["estimated"]["scoring_method"] and body["estimated"]["rubric_version"]
    history = await get(client, token, "/history")
    assert history["items"][0]["kind"] == "ielts_mock" and history["items"][0]["estimated_band"] == 6.0

    tutor_token, sid, _ = await begin_tutor(client, emails, fake_llm, email="c@example.com")
    ended = await client.post(f"{API}/tutor/sessions/{sid}/end", headers=auth(tutor_token))
    assert ended.status_code == 200
    mine = await get(client, tutor_token, "/overview")
    assert mine["measured"]["tutor_conversations"] == 1 and mine["measured"]["sessions"] == 1
    assert mine["estimated"]["latest_overall"] is None
