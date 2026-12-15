import httpx

API = "/api/v1"
CSRF = {"X-Requested-With": "XMLHttpRequest"}
GOOD_PASSWORD = "correct horse battery staple"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def register(
    client: httpx.AsyncClient, email: str, password: str = GOOD_PASSWORD, **over
) -> httpx.Response:
    body = {
        "email": email,
        "password": password,
        "full_name": "Test Learner",
        "accept_terms": True,
        "confirm_age": True,
        **over,
    }
    return await client.post(f"{API}/auth/register", json=body)


async def register_verified(
    client: httpx.AsyncClient, emails, email: str, password: str = GOOD_PASSWORD
) -> None:
    assert (await register(client, email, password)).status_code == 202
    token = emails.token_from_last()
    assert (await client.post(f"{API}/auth/verify-email", json={"token": token})).status_code == 200


async def login(client: httpx.AsyncClient, email: str, password: str = GOOD_PASSWORD) -> httpx.Response:
    return await client.post(f"{API}/auth/login", json={"email": email, "password": password})


async def signed_in(client: httpx.AsyncClient, emails, email: str) -> str:
    """Register, verify and log in. Returns the access token. The client keeps the refresh cookie."""
    await register_verified(client, emails, email)
    response = await login(client, email)
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


async def grant_role(engine, email: str, role: str) -> None:
    from sqlalchemy import text

    async with engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO user_roles (user_id, role_id) "
                "SELECT u.id, r.id FROM users u, roles r WHERE u.email = :e AND r.name = :r"
            ),
            {"e": email, "r": role},
        )


async def user_id(engine, email: str):
    from sqlalchemy import text

    async with engine.connect() as conn:
        return (await conn.execute(text("SELECT id FROM users WHERE email = :e"), {"e": email})).scalar_one()
