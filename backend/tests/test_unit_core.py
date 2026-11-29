"""Pure unit tests: no database."""

import time

from app.core.enums import AccountType, CompanyRole
from app.core.ids import uuid7
from app.core.permissions import (
    ADMIN_ONLY_PERMISSIONS,
    ADMIN_PERMISSIONS,
    CANDIDATE_PERMISSIONS,
    RECRUITER_PERMISSIONS,
    Permission,
    permissions_for,
)
from app.core.rate_limit import MemoryRateLimiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.modules.companies.service import slugify


def test_every_permission_is_assigned_to_some_role() -> None:
    assigned = CANDIDATE_PERMISSIONS | ADMIN_PERMISSIONS
    assert set(Permission) == assigned


def test_candidate_and_company_permissions_are_disjoint() -> None:
    assert not CANDIDATE_PERMISSIONS & ADMIN_PERMISSIONS


def test_recruiter_lacks_admin_only_permissions() -> None:
    assert not RECRUITER_PERMISSIONS & ADMIN_ONLY_PERMISSIONS
    assert ADMIN_PERMISSIONS >= RECRUITER_PERMISSIONS


def test_permissions_for_roles() -> None:
    assert permissions_for(AccountType.candidate, None) == CANDIDATE_PERMISSIONS
    assert permissions_for(AccountType.company_member, CompanyRole.admin) == ADMIN_PERMISSIONS
    assert (
        permissions_for(AccountType.company_member, CompanyRole.recruiter) == RECRUITER_PERMISSIONS
    )
    assert permissions_for(AccountType.company_member, None) == frozenset()
    # Platform admins get no product access to tenant or candidate data.
    assert permissions_for(AccountType.platform_admin, None) == frozenset()


def test_uuid7_is_version_7_and_time_ordered() -> None:
    first = uuid7()
    time.sleep(0.002)
    second = uuid7()
    assert first.version == 7 and second.version == 7
    assert first.variant == "specified in RFC 4122"
    assert first < second


def test_password_hashing() -> None:
    h = hash_password("a-long-password")
    assert h.startswith("$argon2id$")
    assert verify_password(h, "a-long-password")
    assert not verify_password(h, "wrong-password")
    assert not verify_password(None, "anything")
    assert not verify_password("not-a-hash", "anything")


def test_access_token_roundtrip_and_tamper() -> None:
    from uuid import uuid4

    uid, sid = uuid4(), uuid4()
    token = create_access_token(uid, sid)
    claims = decode_access_token(token)
    assert claims is not None and claims["sub"] == str(uid) and claims["sid"] == str(sid)
    assert decode_access_token(token[:-2] + "xx") is None
    assert decode_access_token("garbage") is None


def test_slugify() -> None:
    assert slugify("Acme Corp, Inc.") == "acme-corp-inc"
    assert slugify("Café Zürich") == "cafe-zurich"
    assert slugify("!!!") == "company"


async def test_memory_rate_limiter_window() -> None:
    rl = MemoryRateLimiter()
    assert [await rl.hit("k", 2, 60) for _ in range(2)] == [0, 0]
    assert await rl.hit("k", 2, 60) > 0
    assert await rl.hit("other", 2, 60) == 0


async def test_redis_rate_limiter_against_real_redis() -> None:
    import uuid

    import pytest
    from redis.asyncio import Redis

    from app.core.config import settings
    from app.core.rate_limit import RedisRateLimiter

    try:
        await Redis.from_url(settings.redis_url).ping()
    except Exception:
        pytest.skip("redis not reachable")
    rl = RedisRateLimiter(settings.redis_url)
    key = f"test:{uuid.uuid4().hex}"
    assert [await rl.hit(key, 3, 60) for _ in range(3)] == [0, 0, 0]
    retry = await rl.hit(key, 3, 60)
    assert 0 < retry <= 61


async def test_llm_gateway_fails_fast_on_exhausted_quota() -> None:
    """A quota error is permanent: one request, no backoff retries, a clear error."""
    import httpx
    import pytest

    from app.ai.llm import LLMError, OpenAIClient, load_prompt

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            429, json={"error": {"type": "insufficient_quota", "code": "credit_balance_exhausted"}}
        )

    client = OpenAIClient("sk-test", transport=httpx.MockTransport(handler))
    with pytest.raises(LLMError, match="429"):
        await client.text(load_prompt("jd_generate"), "brief")
    assert calls == 1


async def test_llm_gateway_retries_transient_rate_limits(monkeypatch: object) -> None:
    import httpx

    from app.ai import llm

    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(llm, "_sleep", no_sleep)  # type: ignore[attr-defined]
    replies = [
        httpx.Response(429, json={"error": {"type": "requests", "code": "rate_limit_exceeded"}}),
        httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}], "usage": {}}),
    ]
    client = llm.OpenAIClient("sk-test", transport=httpx.MockTransport(lambda r: replies.pop(0)))
    res = await client.text(llm.load_prompt("jd_generate"), "brief")
    assert res.value == "ok"
