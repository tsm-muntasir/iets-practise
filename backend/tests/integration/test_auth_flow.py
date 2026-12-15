import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from tests.integration.helpers import (
    API,
    CSRF,
    GOOD_PASSWORD,
    bearer,
    login,
    register,
    register_verified,
    signed_in,
)

pytestmark = pytest.mark.db


# ---- registration and verification -------------------------------------------------------------
async def test_register_sends_verification_email_and_verify_marks_email(client, emails):
    response = await register(client, "ada@example.com")
    assert response.status_code == 202
    assert len(emails.sent) == 1 and "confirm" in emails.sent[0].subject.lower()
    token = emails.token_from_last()

    access = (await _login_unverified(client, "ada@example.com"))["access_token"]
    assert (await client.get(f"{API}/auth/me", headers=bearer(access))).json()["email_verified"] is False

    assert (await client.post(f"{API}/auth/verify-email", json={"token": token})).status_code == 200
    assert (await client.get(f"{API}/auth/me", headers=bearer(access))).json()["email_verified"] is True


async def _login_unverified(client, email):
    response = await login(client, email)
    assert response.status_code == 200
    return response.json()


async def test_verification_link_is_single_use(client, emails):
    await register(client, "ada@example.com")
    token = emails.token_from_last()
    assert (await client.post(f"{API}/auth/verify-email", json={"token": token})).status_code == 200
    again = await client.post(f"{API}/auth/verify-email", json={"token": token})
    assert again.status_code == 400 and again.json()["error"]["code"] == "invalid_token"


async def test_expired_verification_link_is_rejected(client, emails, engine):
    await register(client, "ada@example.com")
    token = emails.token_from_last()
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE auth_tokens SET expires_at = now() - interval '1 minute'"))
    assert (await client.post(f"{API}/auth/verify-email", json={"token": token})).status_code == 400


async def test_register_rejects_weak_password_without_echoing_it(client):
    response = await register(client, "ada@example.com", "password123")
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "weak_password" and body["error"]["details"]["problems"]
    assert "password123" not in response.text


async def test_validation_errors_never_echo_input(client):
    response = await client.post(
        f"{API}/auth/login", json={"email": "not-an-email", "password": "hunter2-secret"}
    )
    assert response.status_code == 422
    assert "hunter2-secret" not in response.text


@pytest.mark.parametrize("field", ["accept_terms", "confirm_age"])
async def test_register_requires_terms_and_age_confirmation(client, field):
    response = await register(client, "ada@example.com", **{field: False})
    assert response.status_code == 422
    assert response.json()["error"]["code"] in ("terms_required", "age_required")


async def test_duplicate_registration_looks_identical_and_creates_no_second_account(client, emails, engine):
    first = await register(client, "ada@example.com")
    second = await register(client, "ADA@example.com")  # case-insensitive
    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()
    assert "already have" in emails.sent[-1].subject.lower()
    async with engine.connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM users"))).scalar_one() == 1


async def test_registration_stores_terms_age_and_default_role(client, engine):
    await register(client, "ada@example.com")
    async with engine.connect() as conn:
        row = (
            await conn.execute(
                text(
                    "SELECT u.terms_accepted_at, u.terms_version, u.age_confirmed_at, "
                    "u.password_hash, r.name "
                    "FROM users u JOIN user_roles ur ON ur.user_id = u.id JOIN roles r ON r.id = ur.role_id"
                )
            )
        ).one()
    assert row.terms_accepted_at and row.age_confirmed_at and row.terms_version
    assert row.name == "learner"
    assert row.password_hash.startswith("$argon2id$")  # hashed with Argon2id, never plain


# ---- login ------------------------------------------------------------------------------------
async def test_login_sets_httponly_scoped_refresh_cookie(client, emails):
    await register_verified(client, emails, "ada@example.com")
    response = await login(client, "ada@example.com")
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "sm_refresh=" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert "path=/api/v1/auth" in cookie
    assert "refresh_token" not in response.text  # the refresh token never appears in the body


async def test_wrong_password_and_unknown_email_are_indistinguishable(client, emails):
    await register_verified(client, emails, "ada@example.com")
    wrong = await login(client, "ada@example.com", "definitely-wrong-password")
    unknown = await login(client, "nobody@example.com", "definitely-wrong-password")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "invalid_credentials"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


async def test_login_is_rate_limited_per_account(client, emails):
    await register_verified(client, emails, "ada@example.com")
    for _ in range(6):
        assert (await login(client, "ada@example.com", "wrong-password-xyz")).status_code == 401
    blocked = await login(client, "ada@example.com", GOOD_PASSWORD)  # even the right password is blocked
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0


async def test_me_requires_a_valid_token(client, emails):
    assert (await client.get(f"{API}/auth/me")).status_code == 401
    assert (await client.get(f"{API}/auth/me", headers=bearer("garbage"))).status_code == 401


async def test_expired_access_token_is_reported_as_expired(client, emails, test_settings):
    from app.core.security import create_access_token

    await register_verified(client, emails, "ada@example.com")
    access = (await login(client, "ada@example.com")).json()["access_token"]
    user_id = uuid.UUID((await client.get(f"{API}/auth/me", headers=bearer(access))).json()["id"])
    expired, _ = create_access_token(
        user_id=user_id,
        secret=test_settings.secret_key.get_secret_value(),
        now=datetime.now(UTC) - timedelta(hours=1),
        minutes=15,
    )
    response = await client.get(f"{API}/auth/me", headers=bearer(expired))
    assert response.status_code == 401 and response.json()["error"]["code"] == "token_expired"


async def test_token_signed_with_another_key_is_rejected(client, emails):
    from app.core.security import create_access_token

    forged, _ = create_access_token(
        user_id=uuid.uuid4(),
        secret="a-different-secret-key-0123456789abcdef",
        now=datetime.now(UTC),
        minutes=15,
    )
    assert (await client.get(f"{API}/auth/me", headers=bearer(forged))).status_code == 401


async def test_suspended_account_cannot_log_in_or_use_existing_token(client, emails, engine):
    access = await signed_in(client, emails, "ada@example.com")
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE users SET status = 'suspended'"))
    assert (await client.get(f"{API}/auth/me", headers=bearer(access))).status_code == 403
    response = await login(client, "ada@example.com")
    assert response.status_code == 403 and response.json()["error"]["code"] == "account_suspended"


# ---- refresh rotation -------------------------------------------------------------------------
async def test_refresh_rotates_the_token_and_returns_a_working_access_token(client, emails):
    await signed_in(client, emails, "ada@example.com")
    old_cookie = client.cookies.get("sm_refresh")
    response = await client.post(f"{API}/auth/refresh", headers=CSRF)
    assert response.status_code == 200
    assert client.cookies.get("sm_refresh") != old_cookie
    me = await client.get(f"{API}/auth/me", headers=bearer(response.json()["access_token"]))
    assert me.status_code == 200


async def test_refresh_requires_csrf_header_and_allowed_origin(client, emails):
    await signed_in(client, emails, "ada@example.com")
    assert (await client.post(f"{API}/auth/refresh")).status_code == 403
    evil = await client.post(f"{API}/auth/refresh", headers={**CSRF, "Origin": "https://evil.example"})
    assert evil.status_code == 403 and evil.json()["error"]["code"] == "csrf_origin_rejected"


def _with_cookie(raw: str) -> dict[str, str]:
    return {**CSRF, "Cookie": f"sm_refresh={raw}"}


async def test_reused_refresh_token_revokes_the_whole_family(client, make_client, emails, engine):
    await signed_in(client, emails, "ada@example.com")
    stolen = client.cookies.get("sm_refresh")
    assert (await client.post(f"{API}/auth/refresh", headers=CSRF)).status_code == 200
    newest = client.cookies.get("sm_refresh")
    # Make the rotation old enough that presenting the old token again is reuse, not a race.
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE auth_sessions SET revoked_at = now() - interval '5 minutes' "
                "WHERE revoked_reason = 'rotated'"
            )
        )
    attacker = make_client()
    reuse = await attacker.post(f"{API}/auth/refresh", headers=_with_cookie(stolen))
    assert reuse.status_code == 401 and reuse.json()["error"]["code"] == "session_revoked"
    # The legitimate newest token from the same family is dead too.
    victim = make_client()
    assert (await victim.post(f"{API}/auth/refresh", headers=_with_cookie(newest))).status_code == 401


async def test_immediate_second_refresh_is_a_race_and_does_not_revoke(client, make_client, emails):
    await signed_in(client, emails, "ada@example.com")
    first = client.cookies.get("sm_refresh")
    assert (await client.post(f"{API}/auth/refresh", headers=CSRF)).status_code == 200
    newest = client.cookies.get("sm_refresh")
    second_tab = make_client()
    race = await second_tab.post(f"{API}/auth/refresh", headers=_with_cookie(first))
    assert race.status_code == 409 and race.json()["error"]["code"] == "refresh_in_progress"
    assert (await make_client().post(f"{API}/auth/refresh", headers=_with_cookie(newest))).status_code == 200


async def test_refresh_without_cookie_is_unauthorised(client):
    response = await client.post(f"{API}/auth/refresh", headers=CSRF)
    assert response.status_code == 401 and response.json()["error"]["code"] == "invalid_refresh"


async def test_logout_revokes_the_refresh_token(client, make_client, emails):
    await signed_in(client, emails, "ada@example.com")
    cookie = client.cookies.get("sm_refresh")
    assert (await client.post(f"{API}/auth/logout", headers=CSRF)).status_code == 204
    assert (await make_client().post(f"{API}/auth/refresh", headers=_with_cookie(cookie))).status_code == 401


async def test_logout_all_ends_every_device(client, make_client, emails):
    access = await signed_in(client, emails, "ada@example.com")
    second = make_client()
    assert (await login(second, "ada@example.com")).status_code == 200
    assert (await client.post(f"{API}/auth/logout-all", headers=bearer(access))).status_code == 204
    assert (await second.post(f"{API}/auth/refresh", headers=CSRF)).status_code == 401


# ---- sessions list and ownership ---------------------------------------------------------------
async def test_user_can_list_and_revoke_own_sessions_but_not_others(client, make_client, emails):
    access_a = await signed_in(client, emails, "ada@example.com")
    other = make_client()
    access_b = await signed_in(other, emails, "bob@example.com")

    sessions_a = (await client.get(f"{API}/auth/sessions", headers=bearer(access_a))).json()
    sessions_b = (await other.get(f"{API}/auth/sessions", headers=bearer(access_b))).json()
    assert len(sessions_a) == 1 and sessions_a[0]["current"] is True
    assert "token" not in sessions_a[0]

    # Bob tries to revoke Ada's session by id: indistinguishable from "does not exist".
    foreign = await other.delete(f"{API}/auth/sessions/{sessions_a[0]['id']}", headers=bearer(access_b))
    assert foreign.status_code == 404
    assert (await client.post(f"{API}/auth/refresh", headers=CSRF)).status_code == 200  # Ada unaffected

    assert (
        await other.delete(f"{API}/auth/sessions/{sessions_b[0]['id']}", headers=bearer(access_b))
    ).status_code == 204


# ---- password reset ----------------------------------------------------------------------------
async def test_forgot_password_answers_identically_and_only_emails_real_accounts(client, emails):
    await register_verified(client, emails, "ada@example.com")
    sent_before = len(emails.sent)
    known = await client.post(f"{API}/auth/forgot-password", json={"email": "ada@example.com"})
    unknown = await client.post(f"{API}/auth/forgot-password", json={"email": "nobody@example.com"})
    assert known.status_code == unknown.status_code == 202 and known.json() == unknown.json()
    assert len(emails.sent) == sent_before + 1 and emails.sent[-1].to == "ada@example.com"


async def test_reset_password_flow_changes_password_revokes_sessions_and_is_single_use(client, emails):
    await signed_in(client, emails, "ada@example.com")
    await client.post(f"{API}/auth/forgot-password", json={"email": "ada@example.com"})
    token = emails.token_from_last()
    new_password = "a brand new passphrase 42"

    weak = await client.post(f"{API}/auth/reset-password", json={"token": token, "new_password": "short"})
    assert weak.status_code == 422  # and the link is not consumed by a rejected password
    ok = await client.post(f"{API}/auth/reset-password", json={"token": token, "new_password": new_password})
    assert ok.status_code == 200
    again = await client.post(
        f"{API}/auth/reset-password", json={"token": token, "new_password": new_password}
    )
    assert again.status_code == 400

    assert (await client.post(f"{API}/auth/refresh", headers=CSRF)).status_code == 401  # old session ended
    assert (await login(client, "ada@example.com", GOOD_PASSWORD)).status_code == 401
    assert (await login(client, "ada@example.com", new_password)).status_code == 200


async def test_new_reset_request_invalidates_the_previous_link(client, emails):
    await register_verified(client, emails, "ada@example.com")
    await client.post(f"{API}/auth/forgot-password", json={"email": "ada@example.com"})
    first = emails.token_from_last()
    await client.post(f"{API}/auth/forgot-password", json={"email": "ada@example.com"})
    second = emails.token_from_last()
    body = {"new_password": "another good passphrase 7"}
    assert (await client.post(f"{API}/auth/reset-password", json={"token": first, **body})).status_code == 400
    assert (
        await client.post(f"{API}/auth/reset-password", json={"token": second, **body})
    ).status_code == 200


async def test_resend_verification_for_unverified_user(client, emails):
    await register(client, "ada@example.com")
    access = (await _login_unverified(client, "ada@example.com"))["access_token"]
    first = emails.token_from_last()
    assert (await client.post(f"{API}/auth/resend-verification", headers=bearer(access))).status_code == 202
    second = emails.token_from_last()
    assert first != second
    assert (
        await client.post(f"{API}/auth/verify-email", json={"token": first})
    ).status_code == 400  # superseded
    assert (await client.post(f"{API}/auth/verify-email", json={"token": second})).status_code == 200


# ---- audit and headers -------------------------------------------------------------------------
async def test_security_events_are_audited(client, emails, engine):
    await register_verified(client, emails, "ada@example.com")
    await login(client, "ada@example.com", "wrong-password-xyz")
    await login(client, "ada@example.com")
    async with engine.connect() as conn:
        actions = {r[0] for r in await conn.execute(text("SELECT action FROM audit_logs"))}
    assert {"auth.register", "auth.email_verified", "auth.login_failed", "auth.login"} <= actions


async def test_responses_carry_request_id_and_security_headers(client):
    response = await client.get("/health/live", headers={"X-Request-ID": "abc12345-test"})
    assert response.headers["x-request-id"] == "abc12345-test"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "microphone=(self)" in response.headers["permissions-policy"]
    hostile = await client.get("/health/live", headers={"X-Request-ID": "bad id with spaces\t"})
    assert hostile.headers["x-request-id"] != "bad id with spaces\t"


async def test_auth_responses_are_not_cacheable(client, emails):
    await register_verified(client, emails, "ada@example.com")
    assert (await login(client, "ada@example.com")).headers["cache-control"] == "no-store"
