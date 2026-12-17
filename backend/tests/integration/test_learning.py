"""Vocabulary notebook, grammar coach and daily practice over HTTP."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from app.core.provider_errors import ProviderTimeout
from app.services.grammar_service import ingest_mistakes
from tests.integration.helpers import API, bearer, signed_in, user_id
from tests.integration.test_ielts_exam import full_test
from tests.integration.test_tutor import begin as begin_tutor
from tests.integration.test_tutor import override, queue, say, tutor_turn, used, value

pytestmark = pytest.mark.db
DEFINE = json.dumps(
    {
        "is_english_word": True,
        "definition": "Found everywhere at the same time.",
        "example": "Phones are ubiquitous.",
    }
)


def auth(token: str) -> dict[str, str]:
    return bearer(token)


async def add_word(client, token, word="ubiquitous", definition="Found everywhere.", **extra):
    return await client.post(
        f"{API}/vocabulary/words", json={"word": word, "definition": definition, **extra}, headers=auth(token)
    )


async def review(client, token, word_id, quality):
    return await client.post(
        f"{API}/vocabulary/words/{word_id}/review", json={"quality": quality}, headers=auth(token)
    )


async def today(client, token):
    r = await client.get(f"{API}/practice/today", headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()


# ---- notebook ------------------------------------------------------------------------------------
async def test_anonymous_users_are_refused(client):
    for method, path in (
        ("get", "/vocabulary/words"),
        ("get", "/grammar/patterns"),
        ("get", "/practice/today"),
    ):
        assert (await getattr(client, method)(f"{API}{path}")).status_code == 401


async def test_a_word_can_be_added_listed_edited_and_deleted(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    r = await add_word(client, token, word="  ubiquitous  ")
    assert r.status_code == 201
    word = r.json()
    assert word["word"] == "ubiquitous" and word["status"] == "new" and word["interval_days"] == 0

    listing = (await client.get(f"{API}/vocabulary/words", headers=auth(token))).json()
    assert [w["word"] for w in listing["items"]] == ["ubiquitous"]
    assert listing["due"] == 1 and listing["counts"] == {"new": 1, "learning": 0, "learned": 0}

    edited = await client.patch(
        f"{API}/vocabulary/words/{word['id']}",
        json={"definition": "Everywhere.", "example": None},
        headers=auth(token),
    )
    assert edited.json()["definition"] == "Everywhere." and edited.json()["example"] is None
    assert (
        await client.delete(f"{API}/vocabulary/words/{word['id']}", headers=auth(token))
    ).status_code == 204
    assert (await client.get(f"{API}/vocabulary/words", headers=auth(token))).json()["items"] == []


async def test_the_same_word_cannot_be_saved_twice_whatever_its_case(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    assert (await add_word(client, token, word="Ubiquitous")).status_code == 201
    again = await add_word(client, token, word=" ubiquitous ")
    assert again.status_code == 409 and again.json()["error"]["code"] == "word_exists"


async def test_empty_and_over_long_words_are_refused(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    assert (await add_word(client, token, word="   ")).status_code == 422
    assert (await add_word(client, token, word="x" * 81)).status_code == 422
    assert (await add_word(client, token, word="!!!")).json()["error"]["code"] == "invalid_word"


async def test_the_notebook_has_a_size_limit_from_the_plan(client, emails, engine):
    token = await signed_in(client, emails, "a@example.com")
    await override(engine, await user_id(engine, "a@example.com"), vocabulary_notebook_limit=2)
    assert (await add_word(client, token, word="one")).status_code == 201
    assert (await add_word(client, token, word="two")).status_code == 201
    full = await add_word(client, token, word="three")
    assert full.status_code == 409 and full.json()["error"]["code"] == "notebook_full"
    assert full.json()["error"]["details"]["limit"] == 2


async def test_another_learner_cannot_review_edit_or_delete_a_word(client, make_client, emails):
    token = await signed_in(client, emails, "a@example.com")
    word_id = (await add_word(client, token)).json()["id"]
    other = make_client()
    other_token = await signed_in(other, emails, "b@example.com")
    h = auth(other_token)
    assert (
        await other.post(f"{API}/vocabulary/words/{word_id}/review", json={"quality": 4}, headers=h)
    ).status_code == 404
    assert (
        await other.patch(f"{API}/vocabulary/words/{word_id}", json={"definition": "x"}, headers=h)
    ).status_code == 404
    assert (await other.delete(f"{API}/vocabulary/words/{word_id}", headers=h)).status_code == 404
    assert (await other.get(f"{API}/vocabulary/words", headers=h)).json()["items"] == []


# ---- reviewing -----------------------------------------------------------------------------------
async def test_reviews_follow_sm2_and_are_recorded(client, emails, clock, engine):
    token = await signed_in(client, emails, "a@example.com")
    word_id = (await add_word(client, token)).json()["id"]
    first = (await review(client, token, word_id, 4)).json()
    assert (first["interval_days"], first["repetitions"], first["status"]) == (1, 1, "learning")
    assert datetime.fromisoformat(first["due_at"]) == clock.now + timedelta(days=1)
    clock.advance(86400)
    second = (await review(client, token, word_id, 4)).json()
    assert second["interval_days"] == 6
    clock.advance(86400 * 6)
    lapsed = (await review(client, token, word_id, 1)).json()
    assert (lapsed["interval_days"], lapsed["repetitions"], lapsed["lapses"]) == (1, 0, 1)
    async with engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT quality, interval_before, interval_after FROM vocabulary_reviews ORDER BY reviewed_at, interval_after"
                )
            )
        ).all()
    assert [tuple(r) for r in rows] == [(4, 0, 1), (4, 1, 6), (1, 6, 1)]


async def test_a_word_is_due_again_only_when_its_interval_has_passed(client, emails, clock):
    token = await signed_in(client, emails, "a@example.com")
    word_id = (await add_word(client, token)).json()["id"]
    assert (await client.get(f"{API}/vocabulary/review", headers=auth(token))).json()["total_due"] == 1
    await review(client, token, word_id, 4)
    assert (await client.get(f"{API}/vocabulary/review", headers=auth(token))).json() == {
        "items": [],
        "total_due": 0,
    }
    clock.advance(86400 + 1)
    due = (await client.get(f"{API}/vocabulary/review", headers=auth(token))).json()
    assert due["total_due"] == 1 and due["items"][0]["id"] == word_id


async def test_a_word_becomes_learned_after_a_run_of_good_reviews(client, emails, clock):
    token = await signed_in(client, emails, "a@example.com")
    word_id = (await add_word(client, token)).json()["id"]
    statuses = []
    for _ in range(4):
        item = (await review(client, token, word_id, 5)).json()
        statuses.append((item["interval_days"], item["status"]))
        clock.advance(86400 * item["interval_days"])
    assert statuses == [(1, "learning"), (6, "learning"), (17, "learning"), (49, "learned")]


async def test_quality_outside_zero_to_five_is_refused(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    word_id = (await add_word(client, token)).json()["id"]
    assert (await review(client, token, word_id, 6)).status_code == 422
    assert (await review(client, token, word_id, -1)).status_code == 422


# ---- quiz and suggestions -------------------------------------------------------------------------
async def test_a_quiz_needs_four_words_with_meanings_and_marks_answers(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    for w in ("alpha", "beta", "gamma"):
        await add_word(client, token, word=w, definition=f"meaning of {w}")
    too_few = await client.get(f"{API}/vocabulary/quiz", headers=auth(token))
    assert too_few.status_code == 409 and too_few.json()["error"]["code"] == "not_enough_words"
    await add_word(client, token, word="delta", definition="meaning of delta")
    await add_word(client, token, word="epsilon", definition="meaning of epsilon")

    questions = (await client.get(f"{API}/vocabulary/quiz", headers=auth(token))).json()["questions"]
    assert len(questions) == 5
    for q in questions:
        assert len(q["options"]) == 4 and q["item_id"] in [o["id"] for o in q["options"]]
        assert len({o["text"] for o in q["options"]}) == 4
    q = questions[0]
    right = await client.post(
        f"{API}/vocabulary/quiz/answer",
        json={"item_id": q["item_id"], "chosen_id": q["item_id"]},
        headers=auth(token),
    )
    assert right.json()["correct"] is True and right.json()["correct_definition"].startswith("meaning of")
    other = next(o["id"] for o in q["options"] if o["id"] != q["item_id"])
    wrong = await client.post(
        f"{API}/vocabulary/quiz/answer",
        json={"item_id": q["item_id"], "chosen_id": other},
        headers=auth(token),
    )
    assert wrong.json()["correct"] is False


async def test_a_suggested_meaning_is_labelled_as_ai_and_takes_one_text_request(client, emails, fake_llm):
    token = await signed_in(client, emails, "a@example.com")
    queue(fake_llm, DEFINE)
    r = await client.post(f"{API}/vocabulary/suggest", json={"word": "ubiquitous"}, headers=auth(token))
    assert r.status_code == 200
    body = r.json()
    assert body["ai_generated"] is True and body["definition"].startswith("Found everywhere")
    assert await used(client, token, "ai_text_requests") == 1
    assert (
        '<untrusted_data name="word">\nubiquitous\n</untrusted_data>'
        in fake_llm.requests[0].messages[0].content
    )


async def test_something_that_is_not_a_word_is_refused(client, emails, fake_llm):
    token = await signed_in(client, emails, "a@example.com")
    queue(fake_llm, json.dumps({"is_english_word": False, "definition": "", "example": ""}))
    r = await client.post(f"{API}/vocabulary/suggest", json={"word": "qwertyzx"}, headers=auth(token))
    assert r.status_code == 422 and r.json()["error"]["code"] == "not_a_word"


async def test_suggestions_are_unavailable_without_the_model_and_a_failure_gives_the_request_back(
    client, emails, fake_llm, app_state
):
    token = await signed_in(client, emails, "a@example.com")
    queue(fake_llm, ProviderTimeout("slow"))
    assert (
        await client.post(f"{API}/vocabulary/suggest", json={"word": "word"}, headers=auth(token))
    ).status_code == 503
    assert await used(client, token, "ai_text_requests") == 0
    app_state.gateway = None
    gone = await client.post(f"{API}/vocabulary/suggest", json={"word": "word"}, headers=auth(token))
    assert gone.status_code == 503 and gone.json()["error"]["code"] == "suggest_unavailable"


# ---- grammar ---------------------------------------------------------------------------------------
async def save(app_state, uid, items, source="tutor", source_id="s1"):
    await ingest_mistakes(app_state.session_factory, uid, source=source, source_id=source_id, items=items)


def mistake(category: str, said: str, better: str = "fixed sentence") -> tuple[str, str, str, str]:
    return (category, said, better, "Because it is the rule.")


async def test_patterns_group_the_learners_own_mistakes_and_flag_repeats(client, emails, app_state, engine):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    assert (await client.get(f"{API}/grammar/patterns", headers=auth(token))).json() == {
        "total": 0,
        "patterns": [],
    }
    await save(
        app_state,
        uid,
        [
            mistake("article", "I saw dog"),
            mistake("article", "She is teacher"),
            mistake("article", "He has car"),
            mistake("tense", "I go yesterday"),
        ],
    )
    body = (await client.get(f"{API}/grammar/patterns", headers=auth(token))).json()
    assert body["total"] == 4
    first, second = body["patterns"]
    assert (first["category"], first["count"], first["repeated"], first["label"]) == (
        "article",
        3,
        True,
        "Articles (a, an, the)",
    )
    assert (second["category"], second["count"], second["repeated"]) == ("tense", 1, False)
    assert len(first["examples"]) == 3 and first["examples"][0]["explanation"]


async def test_the_same_mistake_from_the_same_source_is_saved_once_and_unknown_kinds_become_other(
    client, emails, app_state, engine
):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    await save(app_state, uid, [mistake("article", "I saw dog"), mistake("article", "  i SAW dog! ")])
    await save(app_state, uid, [mistake("article", "I saw dog")])
    await save(app_state, uid, [mistake("collocations", "make a photo")], source_id="s2")
    patterns = (await client.get(f"{API}/grammar/patterns", headers=auth(token))).json()["patterns"]
    assert {p["category"]: p["count"] for p in patterns} == {"article": 1, "other": 1}


async def test_mistakes_can_be_filtered_by_kind_and_unknown_kinds_are_refused(
    client, emails, app_state, engine
):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    await save(app_state, uid, [mistake("article", "I saw dog"), mistake("tense", "I go yesterday")])
    only = (await client.get(f"{API}/grammar/mistakes?category=tense", headers=auth(token))).json()[
        "mistakes"
    ]
    assert [m["said"] for m in only] == ["I go yesterday"] and only[0]["label"] == "Verb tenses"
    assert (await client.get(f"{API}/grammar/mistakes?category=nope", headers=auth(token))).status_code == 422


def exercise_reply(blank: bool = True) -> str:
    items = [
        {
            "sentence": f"She is {'____' if blank else 'a'} teacher at a school {i}.",
            "options": ["a", "an", "the"],
            "correct_index": 0,
            "explanation": "Use a before a consonant sound.",
        }
        for i in range(5)
    ]
    return json.dumps({"items": items})


async def test_exercises_need_mistakes_first(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    r = await client.post(f"{API}/grammar/exercises", json={"category": "article"}, headers=auth(token))
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_mistakes_yet"


async def test_exercises_hide_the_answers_until_handed_in_then_mark_them(
    client, emails, fake_llm, app_state, engine
):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    await save(app_state, uid, [mistake("article", "I saw dog", "I saw a dog")])
    queue(fake_llm, exercise_reply())
    made = await client.post(f"{API}/grammar/exercises", json={"category": "article"}, headers=auth(token))
    assert made.status_code == 201
    body = made.json()
    assert len(body["items"]) == 5 and body["ai_generated"] is True and body["completed"] is False
    assert "correct_index" not in made.text and "explanation" not in made.text
    assert await used(client, token, "ai_text_requests") == 1
    sent = fake_llm.requests[0].messages[0].content
    assert '<untrusted_data name="examples">' in sent and "I saw dog -> I saw a dog" in sent

    scored = await client.post(
        f"{API}/grammar/exercises/{body['id']}/submit", json={"answers": [0, 0, 1, 0, 2]}, headers=auth(token)
    )
    assert scored.status_code == 200
    result = scored.json()
    assert (result["score"], result["total"]) == (3, 5)
    assert [r["correct"] for r in result["results"]] == [True, True, False, True, False]
    assert result["results"][2]["correct_index"] == 0 and result["results"][2]["explanation"]
    again = await client.post(
        f"{API}/grammar/exercises/{body['id']}/submit", json={"answers": [0, 0, 0, 0, 0]}, headers=auth(token)
    )
    assert again.status_code == 409 and again.json()["error"]["code"] == "already_completed"


async def test_answers_must_fit_the_exercise_and_belong_to_its_owner(
    client, make_client, emails, fake_llm, app_state, engine
):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    await save(app_state, uid, [mistake("article", "I saw dog")])
    queue(fake_llm, exercise_reply())
    set_id = (
        await client.post(f"{API}/grammar/exercises", json={"category": "article"}, headers=auth(token))
    ).json()["id"]
    url = f"{API}/grammar/exercises/{set_id}/submit"
    assert (await client.post(url, json={"answers": [0, 0]}, headers=auth(token))).json()["error"][
        "code"
    ] == "invalid_answers"
    assert (await client.post(url, json={"answers": [0, 0, 0, 0, 9]}, headers=auth(token))).status_code == 422
    other = make_client()
    other_token = await signed_in(other, emails, "b@example.com")
    assert (
        await other.post(url, json={"answers": [0, 0, 0, 0, 0]}, headers=auth(other_token))
    ).status_code == 404


async def test_an_exercise_with_no_blank_is_rejected_and_the_request_is_given_back(
    client, emails, fake_llm, app_state, engine
):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    await save(app_state, uid, [mistake("article", "I saw dog")])
    queue(fake_llm, exercise_reply(blank=False), exercise_reply(blank=False))  # the repair attempt fails too
    r = await client.post(f"{API}/grammar/exercises", json={"category": "article"}, headers=auth(token))
    assert r.status_code == 502 and r.json()["error"]["code"] == "ai_output_invalid"
    assert await used(client, token, "ai_text_requests") == 0
    assert await value(engine, "SELECT count(*) FROM grammar_exercise_sets") == 0


async def test_tutor_corrections_with_a_category_reach_the_grammar_coach(client, emails, fake_llm):
    token, sid, _ = await begin_tutor(client, emails, fake_llm, feedback_mode="instant")
    reply = json.dumps(
        {
            "reply": "Nice. What next?",
            "corrections": [
                {
                    "said": "I go to the market",
                    "better": "I went to the market",
                    "explanation": "Past tense.",
                    "category": "tense",
                }
            ],
        }
    )
    await say(client, token, sid, "Yesterday I go to the market.", fake_llm, reply)
    patterns = (await client.get(f"{API}/grammar/patterns", headers=auth(token))).json()["patterns"]
    assert [(p["category"], p["count"]) for p in patterns] == [("tense", 1)]


async def test_a_mock_test_adds_its_grammar_issues_and_counts_as_practice(client, emails, fake_llm, engine):
    token = await signed_in(client, emails, "a@example.com")
    await full_test(client, token, fake_llm)
    assert await value(engine, "SELECT count(*) FROM grammar_errors WHERE source = 'mock_test'") == 1
    assert await value(engine, "SELECT count(*) FROM practice_activity WHERE kind = 'mock_test'") == 1


# ---- daily practice -----------------------------------------------------------------------------------
async def test_a_new_learner_gets_a_conversation_and_no_streak(client, emails):
    token = await signed_in(client, emails, "a@example.com")
    body = await today(client, token)
    assert body["streak"] == {"current": 0, "longest": 0, "active_today": False, "days_this_week": 0}
    assert [t["kind"] for t in body["tasks"]] == ["tutor"] and body["minutes_are_estimates"] is True
    assert body["tasks"][0]["suggested_mode"] in (
        "casual",
        "daily",
        "storytelling",
        "travel",
        "debate",
        "business",
        "academic",
    )


async def test_words_that_are_due_and_a_repeated_mistake_each_appear_with_their_reason(
    client, emails, app_state, engine
):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE user_profiles SET daily_minutes = 60"))
    await add_word(client, token, word="alpha")
    await add_word(client, token, word="beta")
    await save(app_state, uid, [mistake("article", "I saw dog"), mistake("article", "She is teacher")])
    tasks = {t["kind"]: t for t in (await today(client, token))["tasks"]}
    assert "2 words are due" in tasks["vocabulary_review"]["reason"]
    assert (
        "2 times" in tasks["grammar_practice"]["reason"]
        and tasks["grammar_practice"]["path"] == "/app/grammar"
    )
    assert "tutor" in tasks


async def test_practising_starts_a_streak_that_grows_day_by_day_and_breaks_after_a_missed_day(
    client, emails, clock
):
    token = await signed_in(client, emails, "a@example.com")
    ids = [(await add_word(client, token, word=w)).json()["id"] for w in ("one", "two", "three")]
    await review(client, token, ids[0], 4)
    assert (await today(client, token))["streak"] == {
        "current": 1,
        "longest": 1,
        "active_today": True,
        "days_this_week": 1,
    }
    clock.advance(86400)
    assert (await today(client, token))["streak"]["current"] == 1  # yesterday still counts until today passes
    await review(client, token, ids[1], 4)
    assert (await today(client, token))["streak"]["current"] == 2
    clock.advance(86400 * 2)  # a whole day with nothing
    stats = (await today(client, token))["streak"]
    assert stats["current"] == 0 and stats["longest"] == 2 and stats["active_today"] is False


async def test_the_day_is_the_learners_own_not_utc(client, emails, clock, engine):
    token = await signed_in(client, emails, "a@example.com")
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE user_profiles SET timezone = 'Asia/Dhaka'"))
    clock.now = datetime(2026, 12, 17, 20, 0, tzinfo=UTC)  # 02:00 on the 18th in Bangladesh
    word_id = (await add_word(client, token)).json()["id"]
    await review(client, token, word_id, 4)
    assert str(await value(engine, "SELECT day FROM practice_activity")) == "2026-12-18"
    body = await today(client, token)
    assert (
        body["date"] == "2026-12-18"
        and body["timezone"] == "Asia/Dhaka"
        and body["streak"]["active_today"] is True
    )


async def test_a_tutor_turn_counts_as_practice_and_marks_that_task_done(client, emails, fake_llm):
    token, sid, _ = await begin_tutor(client, emails, fake_llm)
    await say(client, token, sid, "Hello there", fake_llm, tutor_turn())
    body = await today(client, token)
    assert body["streak"]["active_today"] is True
    assert next(t for t in body["tasks"] if t["kind"] == "tutor")["done"] is True


async def test_the_data_export_includes_the_notebook_mistakes_and_practice_days(
    client, emails, app_state, engine
):
    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    word_id = (await add_word(client, token)).json()["id"]
    await review(client, token, word_id, 4)
    await save(app_state, uid, [mistake("article", "I saw dog")])
    r = await client.post(
        f"{API}/users/me/export", headers={**auth(token), "X-Requested-With": "XMLHttpRequest"}
    )
    data = r.json()
    assert [w["word"] for w in data["vocabulary"]] == ["ubiquitous"]
    assert [m["said"] for m in data["grammar_mistakes"]] == ["I saw dog"]
    assert data["practice_days"][0]["kind"] == "vocabulary_review"


async def test_deleting_an_account_deletes_the_learning_data(client, emails, app_state, engine):
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.services.account_service import purge_due_deletions

    token = await signed_in(client, emails, "a@example.com")
    uid = await user_id(engine, "a@example.com")
    word_id = (await add_word(client, token)).json()["id"]
    await review(client, token, word_id, 4)
    await save(app_state, uid, [mistake("article", "I saw dog")])
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE users SET status = 'pending_deletion', deletion_scheduled_at = now() - interval '1 hour' WHERE id = :u"
            ),
            {"u": uid},
        )
    async with async_sessionmaker(engine, expire_on_commit=False)() as db:
        assert await purge_due_deletions(db, datetime.now(UTC) + timedelta(days=1), None) == 1
    for table in ("user_vocabulary", "vocabulary_reviews", "grammar_errors", "practice_activity"):
        assert await value(engine, f"SELECT count(*) FROM {table}") == 0, table
