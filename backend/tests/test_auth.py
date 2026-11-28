from typing import Any

import httpx
import pytest

from app.core.config import settings
from tests.conftest import API, PASSWORD, ClientFactory, last_token, register, unique_email


async def test_register_candidate_sets_cookies_and_returns_me(client: httpx.AsyncClient) -> None:
    me = await register(client, "candidate", email="Jane.Doe@Example.com", full_name="  Jane Doe ")
    assert me["email"] == "jane.doe@example.com"
    assert me["full_name"] == "Jane Doe"
    assert me["account_type"] == "candidate"
    assert me["email_verified"] is False
    assert me["candidate"]["visibility"] == "private"
    assert me["company"] is None
    assert {"cp_access", "cp_refresh", "cp_csrf"} <= set(client.cookies.keys())

    r = await client.get(f"{API}/auth/me")
    assert r.status_code == 200 and r.json()["id"] == me["id"]


async def test_register_recruiter_has_no_company_yet(client: httpx.AsyncClient) -> None:
    me = await register(client, "company_member")
    assert me["company"] is None and me["candidate"] is None
    state = (await client.get(f"{API}/onboarding/state")).json()
    assert state["next_step"] == "company"


async def test_register_duplicate_email_is_case_insensitive(make_client: ClientFactory) -> None:
    await register(await make_client(), email="dup@example.com")
    r = await (await make_client()).post(
        f"{API}/auth/register",
        json={
            "email": "DUP@example.com",
            "password": PASSWORD,
            "full_name": "X",
            "account_type": "candidate",
            "accept_terms_version": settings.terms_version,
        },
    )
    assert r.status_code == 409 and r.json()["code"] == "email_taken"


@pytest.mark.parametrize(
    ("override", "code"),
    [
        ({"password": "short"}, "validation_error"),
        ({"password": "aaaaaaaaaaaa"}, "validation_error"),
        ({"account_type": "platform_admin"}, "validation_error"),
        ({"email": "not-an-email"}, "validation_error"),
        ({"full_name": "   "}, "validation_error"),
        ({"accept_terms_version": "1999-01-01"}, "terms_outdated"),
    ],
)
async def test_register_validation(
    client: httpx.AsyncClient, override: dict[str, Any], code: str
) -> None:
    body = {
        "email": unique_email(),
        "password": PASSWORD,
        "full_name": "X",
        "account_type": "candidate",
        "accept_terms_version": settings.terms_version,
    } | override
    r = await client.post(f"{API}/auth/register", json=body)
    assert r.status_code == 422
    assert r.headers["content-type"].startswith("application/problem+json")
    assert r.json()["code"] == code


async def test_login_success_and_failure(make_client: ClientFactory) -> None:
    await register(await make_client(), email="login@example.com")
    c = await make_client()
    bad = await c.post(
        f"{API}/auth/login", json={"email": "login@example.com", "password": "wrong-password"}
    )
    assert bad.status_code == 401 and bad.json()["code"] == "invalid_credentials"
    missing = await c.post(
        f"{API}/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}
    )
    assert missing.status_code == 401 and missing.json()["code"] == "invalid_credentials"
    ok = await c.post(
        f"{API}/auth/login", json={"email": "LOGIN@example.com", "password": PASSWORD}
    )
    assert ok.status_code == 200 and ok.json()["email"] == "login@example.com"


async def test_login_is_rate_limited(client: httpx.AsyncClient, limiter: object) -> None:
    body = {"email": "victim@example.com", "password": "wrong-password"}
    codes = [(await client.post(f"{API}/auth/login", json=body)).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5
    assert codes[5] == 429
    r = await client.post(f"{API}/auth/login", json=body)
    assert r.json()["code"] == "rate_limited" and int(r.headers["retry-after"]) > 0


async def test_unauthenticated_and_bad_token(client: httpx.AsyncClient) -> None:
    r = await client.get(f"{API}/auth/me")
    assert r.status_code == 401 and r.json()["code"] == "unauthenticated"
    client.cookies.set("cp_access", "garbage")
    r = await client.get(f"{API}/auth/me")
    assert r.status_code == 401 and r.json()["code"] == "token_invalid"


async def test_mutations_require_csrf_header(make_client: ClientFactory) -> None:
    c = await make_client(csrf=False)
    await register(c, "company_member")
    r = await c.post(f"{API}/companies", json={"name": "No CSRF"})
    assert r.status_code == 403 and r.json()["code"] == "csrf_failed"
    r = await c.post(f"{API}/companies", json={"name": "Wrong"}, headers={"X-CSRF-Token": "nope"})
    assert r.status_code == 403
    token = c.cookies["cp_csrf"]
    r = await c.post(
        f"{API}/companies", json={"name": "With CSRF"}, headers={"X-CSRF-Token": token}
    )
    assert r.status_code == 201
    # Safe methods do not need the header.
    assert (await c.get(f"{API}/auth/me")).status_code == 200


async def test_refresh_rotates_tokens(client: httpx.AsyncClient) -> None:
    await register(client)
    old_refresh = client.cookies["cp_refresh"]
    r = await client.post(f"{API}/auth/refresh")
    assert r.status_code == 204
    assert client.cookies["cp_refresh"] != old_refresh
    assert (await client.get(f"{API}/auth/me")).status_code == 200


async def test_refresh_reuse_revokes_family(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "refresh_reuse_grace_seconds", 0)
    await register(client)
    stolen = client.cookies["cp_refresh"]
    assert (await client.post(f"{API}/auth/refresh")).status_code == 204

    # Attacker replays the rotated token.
    client.cookies.set("cp_refresh", stolen)
    r = await client.post(f"{API}/auth/refresh")
    assert r.status_code == 401 and r.json()["code"] == "refresh_reused"
    # The legitimate user's session (same family) is now dead too.
    r = await client.get(f"{API}/auth/me")
    assert r.status_code == 401


async def test_refresh_within_grace_window_is_tolerated(client: httpx.AsyncClient) -> None:
    await register(client)
    token = client.cookies["cp_refresh"]
    assert (await client.post(f"{API}/auth/refresh")).status_code == 204
    # A second tab refreshing with the same token moments later is a benign race.
    client.cookies.set("cp_refresh", token)
    assert (await client.post(f"{API}/auth/refresh")).status_code == 204
    assert (await client.get(f"{API}/auth/me")).status_code == 200


async def test_refresh_with_garbage(client: httpx.AsyncClient) -> None:
    assert (await client.post(f"{API}/auth/refresh")).status_code == 401
    client.cookies.set("cp_refresh", "not-a-token")
    r = await client.post(f"{API}/auth/refresh")
    assert r.status_code == 401 and r.json()["code"] == "refresh_invalid"


async def test_logout_revokes_session(client: httpx.AsyncClient) -> None:
    await register(client)
    access = client.cookies["cp_access"]
    assert (await client.post(f"{API}/auth/logout")).status_code == 204
    assert "cp_access" not in client.cookies
    # Even a copy of the old access token stops working immediately.
    client.cookies.set("cp_access", access)
    r = await client.get(f"{API}/auth/me")
    assert r.status_code == 401 and r.json()["code"] == "session_revoked"


async def test_verify_email(client: httpx.AsyncClient, outbox: list[Any]) -> None:
    await register(client)
    token = last_token(outbox, "/verify-email?token=")
    assert (await client.post(f"{API}/auth/verify-email", json={"token": token})).status_code == 204
    assert (await client.get(f"{API}/auth/me")).json()["email_verified"] is True
    # Single use.
    r = await client.post(f"{API}/auth/verify-email", json={"token": token})
    assert r.status_code == 400 and r.json()["code"] == "token_invalid"


async def test_password_reset_flow(make_client: ClientFactory, outbox: list[Any]) -> None:
    device = await make_client()
    await register(device, email="reset@example.com")

    anon = await make_client()
    r = await anon.post(f"{API}/auth/password/forgot", json={"email": "reset@example.com"})
    assert r.status_code == 204
    # Unknown emails get the same response and no email.
    sent = len(outbox)
    r = await anon.post(f"{API}/auth/password/forgot", json={"email": "ghost@example.com"})
    assert r.status_code == 204 and len(outbox) == sent

    token = last_token(outbox, "/reset-password?token=")
    new_pw = "a-brand-new-password"
    r = await anon.post(f"{API}/auth/password/reset", json={"token": token, "new_password": new_pw})
    assert r.status_code == 204

    # All existing sessions are signed out.
    assert (await device.get(f"{API}/auth/me")).status_code == 401
    old = await anon.post(
        f"{API}/auth/login", json={"email": "reset@example.com", "password": PASSWORD}
    )
    assert old.status_code == 401
    new = await anon.post(
        f"{API}/auth/login", json={"email": "reset@example.com", "password": new_pw}
    )
    assert new.status_code == 200


async def test_errors_are_problem_json(client: httpx.AsyncClient) -> None:
    r = await client.get(f"{API}/does-not-exist")
    assert r.status_code == 404
    body = r.json()
    assert body["code"] == "not_found" and body["status"] == 404 and body["request_id"]
    assert r.headers["x-request-id"] == body["request_id"]
