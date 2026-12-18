import re

import pytest
from sqlalchemy import text

from tests.integration.helpers import API, bearer, signed_in

pytestmark = pytest.mark.db


async def _grant(engine, email: str, role: str) -> None:
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO user_roles (user_id, role_id) "
                "SELECT u.id, r.id FROM users u, roles r WHERE u.email = :e AND r.name = :r"
            ),
            {"e": email, "r": role},
        )


async def test_anonymous_and_ordinary_users_cannot_reach_admin_routes(client, emails):
    anonymous = await client.get(f"{API}/admin/users")
    assert anonymous.status_code == 401
    access = await signed_in(client, emails, "ada@example.com")
    for path in ("/admin/users", "/admin/system/providers"):
        response = await client.get(f"{API}{path}", headers=bearer(access))
        assert response.status_code == 403, path
        assert response.json()["error"]["code"] == "forbidden"


async def test_every_admin_route_in_the_app_is_permission_guarded(client, emails, app_state, test_settings):
    """New admin routes cannot be added without a guard: enumerate them from the route table."""
    from app.main import create_app

    app = create_app(test_settings, app_state)
    access = await signed_in(client, emails, "ada@example.com")
    # include_router() flattens routes, so each carries its full path. Match on that, and use the
    # OpenAPI schema (which lists every real route) as a cross-check.
    admin_routes = sorted(
        {
            (path, method.upper())
            for path, ops in app.openapi()["paths"].items()
            if path.startswith(f"{API}/admin")
            for method in ops
        }
    )
    assert admin_routes, "no admin routes found"
    for path, method in admin_routes:
        # A real-looking id: the guard must answer before anything looks the row up.
        path = re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", path)
        assert "{" not in path
        anonymous = await client.request(method, path)
        ordinary = await client.request(method, path, headers=bearer(access))
        assert anonymous.status_code == 401, (method, path)
        assert ordinary.status_code == 403, (method, path)


async def test_admin_role_grants_access_and_listing_is_paginated_and_filterable(client, emails, engine):
    access = await signed_in(client, emails, "admin@example.com")
    await _grant(engine, "admin@example.com", "admin")
    for i in range(3):
        await signed_in(client, emails, f"learner{i}@example.com")
    # signed_in logs the shared client in as the latest user; use the admin token explicitly.
    listing = await client.get(f"{API}/admin/users?page_size=2&page=1", headers=bearer(access))
    assert listing.status_code == 200
    body = listing.json()
    assert body["total"] == 4 and len(body["items"]) == 2 and body["page_size"] == 2
    assert "password_hash" not in listing.text
    searched = await client.get(f"{API}/admin/users?q=learner1", headers=bearer(access))
    assert [u["email"] for u in searched.json()["items"]] == ["learner1@example.com"]
    wildcard = await client.get(f"{API}/admin/users?q=%25", headers=bearer(access))  # '%' must be literal
    assert wildcard.json()["total"] == 0
    assert (await client.get(f"{API}/admin/users?status=bogus", headers=bearer(access))).status_code == 422
    assert (await client.get(f"{API}/admin/users?page_size=1000", headers=bearer(access))).status_code == 422


async def test_permissions_are_granular_per_role(client, emails, engine):
    support = await signed_in(client, emails, "support@example.com")
    await _grant(engine, "support@example.com", "support")
    assert (await client.get(f"{API}/admin/users", headers=bearer(support))).status_code == 200
    assert (await client.get(f"{API}/admin/system/providers", headers=bearer(support))).status_code == 403


async def test_role_revocation_takes_effect_immediately_with_the_same_token(client, emails, engine):
    access = await signed_in(client, emails, "admin@example.com")
    await _grant(engine, "admin@example.com", "admin")
    assert (await client.get(f"{API}/admin/users", headers=bearer(access))).status_code == 200
    async with engine.begin() as conn:
        await conn.execute(
            text("DELETE FROM user_roles WHERE role_id = (SELECT id FROM roles WHERE name = 'admin')")
        )
    assert (await client.get(f"{API}/admin/users", headers=bearer(access))).status_code == 403


async def test_provider_status_endpoint_reports_state_and_never_secret_values(
    client, emails, engine, app_state
):
    access = await signed_in(client, emails, "admin@example.com")
    await _grant(engine, "admin@example.com", "admin")
    response = await client.get(f"{API}/admin/system/providers", headers=bearer(access))
    assert response.status_code == 200
    providers = {p["capability"]: p for p in response.json()["providers"]}
    assert set(providers) == {"llm", "stt", "tts", "pronunciation"}
    assert all(p["state"] == "disabled" for p in providers.values())  # nothing configured in tests
    assert "key" not in response.text.lower().replace("missing_settings", "")
