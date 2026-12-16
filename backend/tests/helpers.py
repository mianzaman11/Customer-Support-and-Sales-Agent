import itertools

from httpx import AsyncClient

from app.services import email_service

_counter = itertools.count()
PASSWORD = "Sup3rSecret!pw"


async def register(client: AsyncClient, email: str | None = None, org: str = "Acme Inc",
                   password: str = PASSWORD) -> dict:
    email = email or f"user{next(_counter)}@example.com"
    resp = await client.post("/api/v1/auth/register", json={
        "email": email, "password": password, "full_name": "Test User", "organization_name": org})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    client.headers["X-CSRF-Token"] = data["csrf_token"]
    client.headers["X-Organization-ID"] = str(data["memberships"][0]["organization_id"])
    return data


async def login(client: AsyncClient, email: str, password: str = PASSWORD) -> dict:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    client.headers["X-CSRF-Token"] = data["csrf_token"]
    return data


def last_token_for(email: str, marker: str) -> str:
    for mail in reversed(email_service.outbox):
        if mail.to == email and marker in mail.body:
            return mail.body.split("token=")[1].split()[0]
    raise AssertionError(f"no email for {email}")
