"""Provider spend cap: every OpenAI request is charged, and requests that could exceed the
budget are refused before they are sent, so features fall back to their offline versions."""

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.ai import budget
from app.ai.llm import LLMError, OpenAIClient, load_prompt, set_llm_override
from app.core.config import settings
from app.core.db import SessionLocal
from tests.conftest import API, Actors


class Transport:
    """Records requests; answers like the Chat Completions / Embeddings API."""

    def __init__(self, prompt_tokens: int = 1_000, completion_tokens: int = 500) -> None:
        self.requests: list[dict[str, Any]] = []
        self.usage = {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if request.url.path.endswith("/embeddings"):
            data = [{"index": i, "embedding": [0.0] * 1536} for i in range(len(body["input"]))]
            return httpx.Response(200, json={"data": data, "usage": {"prompt_tokens": 100}})
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "Draft text."}}], "usage": self.usage}
        )


def client(t: Transport, model: str = "gpt-5-nano") -> OpenAIClient:
    return OpenAIClient("sk-test", model=model, transport=httpx.MockTransport(t))


@pytest.fixture
def cap(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    def set_cap(usd: float) -> None:
        monkeypatch.setattr(settings, "ai_budget_usd", usd)

    set_cap(10.0)
    yield set_cap


async def test_calls_are_charged_at_model_prices(cap: Any) -> None:
    t = Transport(prompt_tokens=1_000_000, completion_tokens=1_000_000)
    await client(t).text(load_prompt("jd_generate"), "brief", max_tokens=100)
    # gpt-5-nano: $0.05 per 1M input + $0.40 per 1M output
    assert await budget.spent() == pytest.approx(0.45, abs=1e-6)
    await client(t).embed(["hello"])  # 100 tokens of text-embedding-3-small
    assert await budget.spent() == pytest.approx(0.45 + 100 * 0.02 / 1e6, abs=1e-6)
    sent = t.requests[0]
    assert sent["model"] == "gpt-5-nano"
    assert sent["reasoning_effort"] == "minimal" and "temperature" not in sent


async def test_requests_that_could_exceed_the_cap_are_refused_before_sending(cap: Any) -> None:
    t = Transport(prompt_tokens=1_000_000, completion_tokens=1_000_000)
    cap(0.50)
    await client(t).text(load_prompt("jd_generate"), "brief", max_tokens=100)  # spends $0.45
    with pytest.raises(LLMError, match="budget reached"):
        await client(t).text(load_prompt("jd_generate"), "brief", max_tokens=100_000)
    assert len(t.requests) == 1  # the second request never left the server


async def test_zero_budget_disables_the_provider(cap: Any) -> None:
    t = Transport()
    cap(0)
    with pytest.raises(LLMError, match=r"\$0"):
        await client(t).embed(["hello"])
    assert t.requests == []


async def test_features_fall_back_when_the_budget_is_spent(actors: Actors, cap: Any) -> None:
    t = Transport()
    set_llm_override(client(t))
    try:
        cap(0)
        r = await actors.recruiter_a.post(
            f"{API}/company/jobs/generate-description",
            json={"title": "Data Engineer", "brief": "Spark pipelines on AWS."},
        )
    finally:
        set_llm_override(None)
    assert r.status_code == 200, r.text
    assert r.json()["provider"] == "offline"
    assert t.requests == []


def test_pricing_is_never_optimistic() -> None:
    assert budget.price("gpt-5-nano-2025-08-07") == budget.PRICING["gpt-5-nano"]
    assert budget.price("some-future-model") == budget.UNKNOWN_PRICE
    # A worst-case estimate covers the whole output allowance.
    body = {
        "model": "gpt-5-nano",
        "messages": [{"content": "x" * 4000}],
        "max_completion_tokens": 1000,
    }
    assert budget.estimate(body) == pytest.approx((1001 * 0.05 + 1000 * 0.40) / 1e6, rel=0.05)


async def test_app_role_cannot_rewrite_spend(cap: Any) -> None:
    await budget.charge(1.25)
    # Direct table access is denied: only the two functions can touch it.
    for stmt in (
        "UPDATE ai_spend SET usd = 0",
        "INSERT INTO ai_spend (period, usd) VALUES ('x', 0)",
    ):
        async with SessionLocal() as db:
            with pytest.raises(DBAPIError):
                await db.execute(text(stmt))
    # And the add function cannot be used to subtract.
    async with SessionLocal() as db:
        await db.execute(text("SELECT cp_ai_add_spend(:p, -5)"), {"p": budget.period_key()})
        await db.commit()
    assert await budget.spent() == pytest.approx(1.25)
