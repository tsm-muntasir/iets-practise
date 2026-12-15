"""Google sign-in with the token endpoint mocked (respx) and the ID-token verifier injected.

These tests prove our flow logic (state, PKCE, linking rules, consent). They do not prove
that Google accepts our credentials. That needs a live run with real client credentials.
"""

from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from sqlalchemy import text

from app.core.tokens import pkce_challenge
from tests.integration.helpers import API, GOOD_PASSWORD, bearer, login, register

pytestmark = pytest.mark.db

TOKEN_URL = "https://oauth2.googleapis.com/token"


def claims(**over):
    return {
        "sub": "google-sub-1",
        "email": "ada@example.com",
        "email_verified": True,
        "name": "Ada Lovelace",
        **over,
    }


@pytest.fixture
def verifier_state(app_state):
    box = {"claims": claims()}

    async def verifier(id_token: str, client_id: str):
        assert client_id == "test-client-id"
        return box["claims"]

    app_state.google_id_token_verifier = verifier
    return box


async def start(client, *, terms=True, age=True) -> tuple[str, dict]:
    response = await client.post(f"{API}/auth/google/start", json={"accept_terms": terms, "confirm_age": age})
    assert response.status_code == 200
    query = parse_qs(urlparse(response.json()["authorization_url"]).query)
    return query["state"][0], query


@respx.mock
async def test_start_builds_pkce_authorization_url(client, verifier_state):
    _, q = await start(client)
    assert q["code_challenge_method"] == ["S256"] and q["response_type"] == ["code"]
    assert q["client_id"] == ["test-client-id"] and "openid" in q["scope"][0]
    assert len(q["code_challenge"][0]) == 43


@respx.mock
async def test_callback_creates_verified_account_and_sends_pkce_verifier(client, verifier_state, engine):
    state, query = await start(client)
    route = respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json={"id_token": "fake"}))
    response = await client.post(f"{API}/auth/google/callback", json={"code": "abc", "state": state})
    assert response.status_code == 200 and "sm_refresh" in response.headers["set-cookie"]

    sent = parse_qs(route.calls.last.request.content.decode())
    assert pkce_challenge(sent["code_verifier"][0]) == query["code_challenge"][0]
    assert sent["client_secret"] == ["test-client-secret"] and sent["grant_type"] == ["authorization_code"]

    me = (await client.get(f"{API}/users/me", headers=bearer(response.json()["access_token"]))).json()
    assert me["email"] == "ada@example.com" and me["email_verified"] is True
    assert me["profile"]["full_name"] == "Ada Lovelace" and me["roles"] == ["learner"]
    assert me["has_password"] is False  # Google-only accounts have no password to re-enter
    async with engine.connect() as conn:
        assert (await conn.execute(text("SELECT password_hash FROM users"))).scalar_one() is None


@respx.mock
async def test_state_is_single_use_and_unknown_state_is_rejected(client, verifier_state):
    state, _ = await start(client)
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json={"id_token": "fake"}))
    assert (
        await client.post(f"{API}/auth/google/callback", json={"code": "abc", "state": state})
    ).status_code == 200
    replay = await client.post(f"{API}/auth/google/callback", json={"code": "abc", "state": state})
    assert replay.status_code == 400 and replay.json()["error"]["code"] == "oauth_invalid_state"
    forged = await client.post(f"{API}/auth/google/callback", json={"code": "abc", "state": "x" * 30})
    assert forged.json()["error"]["code"] == "oauth_invalid_state"


@respx.mock
async def test_new_account_requires_consent(client, verifier_state):
    state, _ = await start(client, terms=False, age=False)
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json={"id_token": "fake"}))
    response = await client.post(f"{API}/auth/google/callback", json={"code": "abc", "state": state})
    assert response.status_code == 422 and response.json()["error"]["code"] == "consent_required"


@respx.mock
async def test_unverified_google_email_is_refused(client, verifier_state):
    verifier_state["claims"] = claims(email_verified=False)
    state, _ = await start(client)
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json={"id_token": "fake"}))
    response = await client.post(f"{API}/auth/google/callback", json={"code": "abc", "state": state})
    assert response.status_code == 400 and response.json()["error"]["code"] == "oauth_email_unverified"


@respx.mock
async def test_google_rejection_and_outage_are_handled(client, verifier_state):
    state, _ = await start(client)
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(400, json={"error": "invalid_grant"}))
    assert (
        await client.post(f"{API}/auth/google/callback", json={"code": "x", "state": state})
    ).status_code == 400
    state, _ = await start(client)
    respx.post(TOKEN_URL).mock(side_effect=httpx.ConnectError("down"))
    outage = await client.post(f"{API}/auth/google/callback", json={"code": "x", "state": state})
    assert outage.status_code == 502 and outage.json()["error"]["code"] == "oauth_unavailable"


@respx.mock
async def test_second_google_login_reuses_the_same_account(client, verifier_state, engine):
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json={"id_token": "fake"}))
    for _ in range(2):
        state, _ = await start(client)
        assert (
            await client.post(f"{API}/auth/google/callback", json={"code": "a", "state": state})
        ).status_code == 200
    async with engine.connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM users"))).scalar_one() == 1
        assert (await conn.execute(text("SELECT count(*) FROM oauth_accounts"))).scalar_one() == 1


@respx.mock
async def test_linking_to_unverified_local_account_removes_the_planted_password(
    client, make_client, verifier_state, engine
):
    """Pre-hijack defence: an attacker registered the victim's address with their own password."""
    attacker = make_client()
    assert (await register(attacker, "ada@example.com", GOOD_PASSWORD)).status_code == 202  # never verified
    attacker_login = await login(attacker, "ada@example.com")
    assert attacker_login.status_code == 200

    state, _ = await start(client)
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json={"id_token": "fake"}))
    assert (
        await client.post(f"{API}/auth/google/callback", json={"code": "a", "state": state})
    ).status_code == 200

    assert (await login(make_client(), "ada@example.com", GOOD_PASSWORD)).status_code == 401  # password gone
    refresh = await attacker.post(f"{API}/auth/refresh", headers={"X-Requested-With": "XMLHttpRequest"})
    assert refresh.status_code == 401  # attacker's session revoked
    async with engine.connect() as conn:
        assert (await conn.execute(text("SELECT count(*) FROM users"))).scalar_one() == 1


@respx.mock
async def test_linking_to_verified_local_account_keeps_password(client, make_client, emails, verifier_state):
    from tests.integration.helpers import register_verified

    await register_verified(make_client(), emails, "ada@example.com")
    state, _ = await start(client)
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json={"id_token": "fake"}))
    assert (
        await client.post(f"{API}/auth/google/callback", json={"code": "a", "state": state})
    ).status_code == 200
    assert (await login(make_client(), "ada@example.com", GOOD_PASSWORD)).status_code == 200


async def test_google_not_configured_reports_503(client, test_settings, app_state):
    app_state.settings = test_settings.model_copy(update={"google_client_id": None})
    from app.main import create_app

    app = create_app(app_state.settings, app_state)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        response = await c.post(f"{API}/auth/google/start", json={})
    assert response.status_code == 503 and response.json()["error"]["code"] == "oauth_not_configured"
