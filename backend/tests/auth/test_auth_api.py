from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from app.main import api
from app.models import AuthToken, User
from tests.helpers import PASSWORD, PROFILE, auth, sign_up

# Adding a public route must be a deliberate change here.
PUBLIC_ROUTES = {
    ("post", "/api/auth/signup"),
    ("post", "/api/auth/login"),
    ("post", "/api/auth/guest"),
    ("post", "/api/eval/token"),
    ("get", "/api/health"),
}


async def log_in(client, email="asha@example.com", password=PASSWORD):
    return await client.post("/api/auth/login", json={"email": email, "password": password})


async def test_every_other_route_requires_login(client):
    routes = {(method, path) for path, item in api.openapi()["paths"].items() for method in item}
    assert PUBLIC_ROUTES < routes
    for method, path in routes - PUBLIC_ROUTES:
        response = await client.request(method, path)
        assert response.status_code == 401, f"{method} {path} is open to anyone"
        assert response.headers["WWW-Authenticate"] == "Bearer"


async def test_health_is_public(client):
    response = await client.get("/api/health")
    assert response.json() == {"status": "ok"}


async def test_sign_up_returns_a_working_token(client):
    token = await sign_up(client)
    me = (await client.get("/api/auth/me", headers=auth(token))).json()
    assert me["email"] == "asha@example.com"
    assert me["kind"] == "registered"
    assert "password" not in str(me)


async def test_password_and_token_are_only_stored_hashed(client, session):
    token = await sign_up(client)
    password_hash = await session.scalar(select(User.password_hash))
    token_hash = await session.scalar(select(AuthToken.token_hash))
    assert password_hash.startswith("$argon2")
    assert PASSWORD not in password_hash
    assert token not in token_hash


async def test_email_can_only_sign_up_once_whatever_its_case(client):
    await sign_up(client)
    response = await client.post(
        "/api/auth/signup",
        json={"email": "ASHA@Example.com", "password": PASSWORD, "profile": PROFILE},
    )
    assert response.status_code == 409


async def test_failed_sign_up_leaves_no_account_behind(client, session):
    response = await client.post(
        "/api/auth/signup",
        json={
            "email": "asha@example.com",
            "password": PASSWORD,
            "profile": PROFILE | {"city": "Atlantis"},
        },
    )
    assert response.status_code == 422
    assert await session.scalar(select(func.count()).select_from(User)) == 0


@pytest.mark.parametrize(
    "change", [{"email": "not-an-email"}, {"password": "short"}, {"profile": None}]
)
async def test_invalid_sign_up_is_rejected(client, change):
    body = {"email": "asha@example.com", "password": PASSWORD, "profile": PROFILE}
    response = await client.post("/api/auth/signup", json=body | change)
    assert response.status_code == 422


async def test_validation_errors_do_not_repeat_the_password(client):
    response = await client.post(
        "/api/auth/signup",
        json={"email": "asha@example.com", "password": "hunter2", "profile": PROFILE},
    )
    assert response.status_code == 422
    assert "hunter2" not in response.text


async def test_log_in_ignores_email_case(client):
    await sign_up(client)
    response = await log_in(client, email="Asha@Example.com")
    assert response.status_code == 200
    me = await client.get("/api/auth/me", headers=auth(response.json()["token"]))
    assert me.status_code == 200


async def test_log_in_does_not_reveal_which_emails_exist(client):
    await sign_up(client)
    wrong_password = await log_in(client, password="wrong password")
    unknown_email = await log_in(client, email="nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


async def test_log_out_revokes_only_that_token(client):
    first = await sign_up(client)
    second = (await log_in(client)).json()["token"]
    assert (await client.post("/api/auth/logout", headers=auth(first))).status_code == 204
    assert (await client.get("/api/auth/me", headers=auth(first))).status_code == 401
    assert (await client.get("/api/auth/me", headers=auth(second))).status_code == 200


async def test_expired_token_is_rejected(client, session):
    token = await sign_up(client)
    await session.execute(
        update(AuthToken).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )
    await session.commit()
    assert (await client.get("/api/auth/me", headers=auth(token))).status_code == 401


async def test_made_up_token_is_rejected(client):
    response = await client.get("/api/auth/me", headers=auth("twg_made_up"))
    assert response.status_code == 401


async def test_guest_gets_a_working_token_without_login_details(client):
    response = await client.post("/api/auth/guest", json={"profile": PROFILE})
    assert response.status_code == 201
    me = (await client.get("/api/auth/me", headers=auth(response.json()["token"]))).json()
    assert me["kind"] == "guest"
    assert me["email"] is None
