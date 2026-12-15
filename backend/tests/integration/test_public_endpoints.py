import pytest

from tests.integration.helpers import API

pytestmark = pytest.mark.db


async def test_plans_are_public_ordered_and_priceless_until_prices_exist(client):
    response = await client.get(f"{API}/plans")
    assert response.status_code == 200
    body = response.json()
    assert [p["code"] for p in body["plans"]] == ["free", "pro", "premium"]
    assert body["payments_enabled"] is False
    assert all(p["prices"] == [] for p in body["plans"])  # nothing hardcoded
    free, pro, premium = (p["entitlements"] for p in body["plans"])
    assert (
        free["speaking_minutes_per_day"],
        pro["speaking_minutes_per_day"],
        premium["speaking_minutes_per_day"],
    ) == (10, 45, 120)


async def test_plan_prices_appear_when_an_admin_adds_them(client, engine):
    from sqlalchemy import text

    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO plan_prices (plan_id, provider, kind, interval, currency, amount_minor) "
                "SELECT id, 'stripe', 'recurring', 'month', 'USD', 1234 FROM subscription_plans WHERE code = 'pro'"
            )
        )
    pro = next(p for p in (await client.get(f"{API}/plans")).json()["plans"] if p["code"] == "pro")
    assert pro["prices"] == [
        {
            "provider": "stripe",
            "kind": "recurring",
            "interval": "month",
            "duration_days": None,
            "currency": "USD",
            "amount_minor": 1234,
        }
    ]


async def test_contact_form_emails_support_with_reply_to(client, emails):
    response = await client.post(
        f"{API}/contact",
        json={"name": "Ada", "email": "ADA@example.com", "message": "I have a question about the plans."},
    )
    assert response.status_code == 202
    sent = emails.sent[-1]
    assert sent.to == "support@example.com" and sent.reply_to == "ada@example.com"
    assert "question about the plans" in sent.text


async def test_contact_form_cannot_inject_headers_through_the_name(client, emails):
    await client.post(
        f"{API}/contact",
        json={
            "name": "Ada\r\nBcc: evil@example.com",
            "email": "ada@example.com",
            "message": "Hello there, a question.",
        },
    )
    assert "Bcc" not in emails.sent[-1].subject and "\n" not in emails.sent[-1].subject


async def test_contact_honeypot_sends_nothing(client, emails):
    response = await client.post(
        f"{API}/contact",
        json={
            "name": "Bot",
            "email": "bot@example.com",
            "message": "Buy cheap pills now!!",
            "website": "http://spam",
        },
    )
    assert response.status_code == 202 and emails.sent == []


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "email": "a@example.com", "message": "long enough message"},
        {"name": "A", "email": "bad", "message": "long enough message"},
        {"name": "A", "email": "a@example.com", "message": "short"},
        {"name": "A", "email": "a@example.com", "message": "x" * 2001},
    ],
)
async def test_contact_validation(client, body):
    assert (await client.post(f"{API}/contact", json=body)).status_code == 422


async def test_contact_is_rate_limited_and_can_be_switched_off(client, emails, app_state, test_settings):
    app_state.settings = test_settings.model_copy(update={"rl_contact_ip": (2, 60)})
    body = {"name": "Ada", "email": "ada@example.com", "message": "A reasonable question here."}
    assert [(await client.post(f"{API}/contact", json=body)).status_code for _ in range(3)] == [202, 202, 429]
    app_state.settings = test_settings.model_copy(update={"support_email": None})
    off = await client.post(f"{API}/contact", json=body)
    assert off.status_code == 503 and off.json()["error"]["code"] == "contact_unavailable"


async def test_cors_allows_only_the_configured_origin(client):
    preflight = await client.options(
        f"{API}/contact", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in {k.lower() for k in preflight.headers}
    ok = await client.options(
        f"{API}/contact", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"}
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
