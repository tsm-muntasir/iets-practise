from datetime import date, timedelta

import pytest
from sqlalchemy import text

from tests.integration.helpers import API, bearer, signed_in

pytestmark = pytest.mark.db

ONBOARDING = {
    "native_language": "Bengali",
    "current_level": "B1",
    "ielts_status": "preparing",
    "ielts_module": "academic",
    "target_band": "7.0",
    "exam_date": (date.today() + timedelta(days=60)).isoformat(),
    "daily_minutes": 30,
    "goals": ["ielts_speaking", "pronunciation", "fluency"],
}


async def test_new_user_has_defaults_and_is_not_onboarded(client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    me = (await client.get(f"{API}/users/me", headers=bearer(access))).json()
    assert me["onboarding_completed"] is False and me["goals"] == []
    assert me["has_password"] is True
    assert me["roles"] == ["learner"]
    assert me["preferences"]["accent"] == "en-GB" and me["preferences"]["recording_retention_days"] == 90
    assert "password_hash" not in str(me)


async def test_onboarding_saves_all_data_points_and_dashboard_can_read_them(client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    response = await client.put(f"{API}/users/me/onboarding", headers=bearer(access), json=ONBOARDING)
    assert response.status_code == 200, response.text
    me = (await client.get(f"{API}/users/me", headers=bearer(access))).json()
    p = me["profile"]
    assert me["onboarding_completed"] is True
    assert (p["native_language"], p["current_level"], p["ielts_status"], p["ielts_module"]) == (
        "Bengali",
        "B1",
        "preparing",
        "academic",
    )
    assert (
        float(p["target_band"]) == 7.0
        and p["daily_minutes"] == 30
        and p["exam_date"] == ONBOARDING["exam_date"]
    )
    assert me["goals"] == sorted(ONBOARDING["goals"])


async def test_onboarding_replaces_previous_goals(client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    await client.put(f"{API}/users/me/onboarding", headers=bearer(access), json=ONBOARDING)
    changed = {**ONBOARDING, "goals": ["grammar"]}
    me = (await client.put(f"{API}/users/me/onboarding", headers=bearer(access), json=changed)).json()
    assert me["goals"] == ["grammar"]


@pytest.mark.parametrize(
    "patch",
    [
        {"target_band": "7.3"},  # not a half band
        {"target_band": "9.5"},
        {"daily_minutes": 20},  # not one of 5/10/15/30/60
        {"goals": []},
        {"goals": ["learn_klingon"]},
        {"current_level": "D9"},
        {"exam_date": (date.today() - timedelta(days=1)).isoformat()},
        {"ielts_module": None},  # required when preparing
        {"target_band": None},  # required when preparing
        {"timezone": "Mars/Olympus"},
    ],
)
async def test_onboarding_validation(client, emails, patch):
    access = await signed_in(client, emails, "ada@example.com")
    response = await client.put(
        f"{API}/users/me/onboarding", headers=bearer(access), json={**ONBOARDING, **patch}
    )
    assert response.status_code == 422, response.text


async def test_not_planning_clears_ielts_fields(client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    body = {
        **ONBOARDING,
        "ielts_status": "not_planning",
        "ielts_module": None,
        "target_band": None,
        "exam_date": None,
    }
    p = (await client.put(f"{API}/users/me/onboarding", headers=bearer(access), json=body)).json()["profile"]
    assert p["target_band"] is None and p["exam_date"] is None and p["ielts_module"] is None


async def test_patch_profile_changes_only_sent_fields(client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    await client.put(f"{API}/users/me/onboarding", headers=bearer(access), json=ONBOARDING)
    me = (await client.patch(f"{API}/users/me", headers=bearer(access), json={"daily_minutes": 15})).json()
    assert me["profile"]["daily_minutes"] == 15 and me["profile"]["native_language"] == "Bengali"


async def test_cannot_set_privileged_or_identity_fields_through_profile_patch(client, emails, engine):
    access = await signed_in(client, emails, "ada@example.com")
    attempt = {
        "email": "evil@example.com",
        "status": "active",
        "roles": ["admin"],
        "email_verified": True,
        "id": "x",
    }
    response = await client.patch(
        f"{API}/users/me", headers=bearer(access), json={"daily_minutes": 15, **attempt}
    )
    assert response.status_code == 200  # unknown fields are ignored, not applied
    async with engine.connect() as conn:
        assert (await conn.execute(text("SELECT email FROM users"))).scalar_one() == "ada@example.com"
        roles = {
            r[0]
            for r in await conn.execute(
                text("SELECT r.name FROM roles r JOIN user_roles ur ON ur.role_id=r.id")
            )
        }
    assert roles == {"learner"}


async def test_preferences_accent_and_retention(client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    url = f"{API}/users/me/preferences"
    updated = await client.patch(
        url, headers=bearer(access), json={"accent": "en-US", "recording_retention_days": 30}
    )
    assert updated.status_code == 200 and updated.json()["accent"] == "en-US"
    assert (await client.get(url, headers=bearer(access))).json()["recording_retention_days"] == 30
    assert (await client.patch(url, headers=bearer(access), json={"accent": "en-AU"})).status_code == 422
    assert (
        await client.patch(url, headers=bearer(access), json={"recording_retention_days": 400})
    ).status_code == 422


async def test_each_user_only_ever_sees_their_own_profile(client, make_client, emails):
    access_a = await signed_in(client, emails, "ada@example.com")
    other = make_client()
    access_b = await signed_in(other, emails, "bob@example.com")
    await client.put(f"{API}/users/me/onboarding", headers=bearer(access_a), json=ONBOARDING)
    bob = (await other.get(f"{API}/users/me", headers=bearer(access_b))).json()
    assert (
        bob["email"] == "bob@example.com" and bob["profile"]["native_language"] is None and bob["goals"] == []
    )
