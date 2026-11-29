"""Embedding spaces: provider fallback and retry, jobs embedded in every space, and
candidates without AI consent staying comparable with every job."""

from collections.abc import Iterator
from typing import Any

import httpx
import psycopg
import pytest

from app.ai.embeddings import LOCAL_MODEL, local_embedding
from app.ai.llm import FakeLLM, LLMError, set_llm_override
from app.core.config import settings
from tests.conftest import API, OWNER_DSN, TEST_DB, Actors, ClientFactory, make_job
from tests.test_matching_api import build_candidate

ME = f"{API}/candidates/me"
PROVIDER = settings.openai_embedding_model


class Provider:
    """A stand-in OpenAI embedding provider that can be switched off (no credit)."""

    def __init__(self) -> None:
        self.up = True
        self.calls = 0
        self.llm = FakeLLM(provider="openai", embedder=self._embed)

    def _embed(self, text: str) -> list[float]:
        self.calls += 1
        if not self.up:
            raise LLMError("provider error 429 (credit_balance_exhausted)")
        # A different space from local: same text, different vector.
        return local_embedding("provider " + text)


@pytest.fixture
def provider() -> Iterator[Provider]:
    p = Provider()
    set_llm_override(p.llm)  # type: ignore[arg-type]
    yield p
    set_llm_override(None)


def rows(sql: str, *params: Any) -> list[tuple[Any, ...]]:
    with psycopg.connect(f"{OWNER_DSN}/{TEST_DB}") as conn:
        return conn.execute(sql, params).fetchall()


async def cid_of(c: httpx.AsyncClient) -> str:
    return str((await c.get(f"{API}/auth/me")).json()["candidate"]["id"])


async def consent(c: httpx.AsyncClient, granted: bool = True) -> None:
    r = await c.post(f"{ME}/consents", json={"consent_type": "ai_processing", "granted": granted})
    assert r.status_code in (200, 201), r.text


async def touch_profile(c: httpx.AsyncClient) -> None:
    """Saving the profile re-queues the candidate's embedding."""
    r = await c.patch(f"{ME}/profile", json={"headline": "Backend Engineer with APIs"})
    assert r.status_code == 200, r.text


def candidate_model(cid: str) -> str:
    ((model,),) = rows(
        "SELECT model FROM candidate_embeddings WHERE candidate_id = %s AND kind = 'profile'", cid
    )
    return str(model)


async def test_fallback_vectors_upgrade_once_the_provider_works(
    make_client: ClientFactory, provider: Provider
) -> None:
    c = await make_client()
    await build_candidate(c)
    cid = await cid_of(c)
    provider.up = False
    await consent(c)
    await touch_profile(c)
    assert candidate_model(cid) == LOCAL_MODEL  # provider failed: local fallback stored

    provider.up = True
    await touch_profile(c)  # same text as before
    assert candidate_model(cid) == PROVIDER  # retried and upgraded, not skipped by the hash

    calls = provider.calls
    await touch_profile(c)
    assert provider.calls == calls  # now genuinely up to date: skipped


async def test_withdrawing_consent_moves_the_candidate_back_to_local(
    make_client: ClientFactory, provider: Provider
) -> None:
    c = await make_client()
    await build_candidate(c)
    cid = await cid_of(c)
    await consent(c)
    await touch_profile(c)
    assert candidate_model(cid) == PROVIDER
    await consent(c, granted=False)
    await touch_profile(c)
    assert candidate_model(cid) == LOCAL_MODEL


async def test_jobs_are_embedded_in_every_space(actors: Actors, provider: Provider) -> None:
    job = await make_job(actors.recruiter_a, title="Senior Backend Engineer", publish=True)
    models = {
        m
        for (m,) in rows(
            "SELECT model FROM job_embeddings WHERE job_id = %s AND kind = 'profile'", job["id"]
        )
    }
    assert models == {LOCAL_MODEL, PROVIDER}

    # Provider down later: the job keeps its vectors and stays matchable.
    provider.up = False
    r = await actors.recruiter_a.patch(
        f"{API}/company/jobs/{job['id']}", json={"title": "Staff Backend Engineer"}
    )
    assert r.status_code == 200, r.text
    ((local_hash, provider_hash),) = rows(
        "SELECT max(content_hash) FILTER (WHERE model = %s), "
        "max(content_hash) FILTER (WHERE model = %s) FROM job_embeddings "
        "WHERE job_id = %s AND kind = 'profile'",
        LOCAL_MODEL,
        PROVIDER,
        job["id"],
    )
    assert local_hash and provider_hash and local_hash != provider_hash


async def test_candidates_without_consent_stay_comparable(
    actors: Actors, make_client: ClientFactory, provider: Provider
) -> None:
    job = await make_job(
        actors.recruiter_a,
        title="Senior Backend Engineer",
        publish=True,
        skills=[{"name": "Python"}, {"name": "PostgreSQL"}],
    )
    with_ai, without_ai = await make_client(), await make_client()
    await build_candidate(with_ai)
    await build_candidate(without_ai)
    await consent(with_ai)
    await touch_profile(with_ai)
    a, b = await cid_of(with_ai), await cid_of(without_ai)
    assert candidate_model(a) == PROVIDER
    assert candidate_model(b) == LOCAL_MODEL

    r = await actors.recruiter_a.get(f"{API}/company/jobs/{job['id']}/recommended-candidates")
    assert r.status_code == 200, r.text
    semantic = {
        x["candidate"]["candidate_id"]: x["match"]["components"]["semantic"]["similarity"]
        for x in r.json()
    }
    # Both are compared in their own space instead of falling back to a neutral score.
    assert semantic[a] is not None
    assert semantic[b] is not None

    # The candidate side works in the local space too.
    recs = (await without_ai.get(f"{ME}/recommendations")).json()
    mine = next(x for x in recs if x["job"]["id"] == job["id"])
    assert mine["match"]["components"]["semantic"]["similarity"] is not None


async def test_talent_search_reaches_both_spaces(
    actors: Actors, make_client: ClientFactory, provider: Provider
) -> None:
    with_ai, without_ai = await make_client(), await make_client()
    await build_candidate(with_ai, title="Data Engineer")
    await build_candidate(without_ai, title="Data Engineer")
    await consent(with_ai)
    await touch_profile(with_ai)
    r = await actors.recruiter_a.post(
        f"{API}/company/talent/search", json={"query": "data engineer python"}
    )
    assert r.status_code == 200, r.text
    found = {x["candidate_id"] for x in r.json() if x.get("match")}
    assert {await cid_of(with_ai), await cid_of(without_ai)} <= found
