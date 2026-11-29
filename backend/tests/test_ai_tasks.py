"""Production AI allowlist: only resume parsing and job-description reading/drafting may use
the provider; every other feature runs its offline version even with a key configured."""

from collections.abc import Iterator

import pytest

from app.ai.llm import FakeLLM, get_llm, set_llm_override
from app.core.config import Settings, settings
from tests.conftest import API, Actors, make_job
from tests.test_aitools import NARRATIVE, consent
from tests.test_matching_api import build_candidate

DEFAULT = Settings.model_fields["ai_allowed_tasks"].default


@pytest.fixture
def production_tasks(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeLLM]:
    monkeypatch.setattr(settings, "ai_allowed_tasks", DEFAULT)
    fake = FakeLLM()
    set_llm_override(fake)
    yield fake
    set_llm_override(None)


def test_default_allowlist_is_resume_and_job_descriptions(production_tasks: FakeLLM) -> None:
    assert DEFAULT == "resume_parse,jd_extract,jd_generate"
    for task in ("resume_parse", "jd_extract", "jd_generate"):
        assert get_llm(task) is production_tasks
    for task in (
        "match_explain",
        "cover_letter",
        "application_note",
        "resume_tailor",
        "application_brief",
        "interview_questions",
        "outreach_draft",
        "rerank",
        "assistant",
        "embed",
        "preference_extract",
    ):
        assert get_llm(task) is None, task


async def test_job_description_drafting_uses_the_provider(
    actors: Actors, production_tasks: FakeLLM
) -> None:
    production_tasks.text_responses["jd_generate"] = "## What you'll do\n- Build pipelines"
    r = await actors.recruiter_a.post(
        f"{API}/company/jobs/generate-description",
        json={"title": "Data Engineer", "brief": "Spark pipelines on AWS."},
    )
    assert r.status_code == 200, r.text
    assert r.json()["provider"] == "fake"


async def test_other_features_stay_offline_with_a_key(
    actors: Actors, make_client: object, production_tasks: FakeLLM
) -> None:
    job = await make_job(actors.recruiter_a, title="Senior Backend Engineer", publish=True)
    cand = await make_client()  # type: ignore[operator]
    await build_candidate(cand)
    await consent(cand)
    production_tasks.structured_responses["match_explain"] = NARRATIVE
    r = await cand.post(f"{API}/candidates/me/jobs/{job['id']}/match-explanation")
    assert r.status_code == 200, r.text
    assert r.json()["provider"] == "offline"
    r = await cand.post(
        f"{API}/candidates/me/jobs/{job['id']}/draft", json={"kind": "cover_letter"}
    )
    assert r.json()["provider"] == "offline"
    assert all(name not in ("match_explain", "cover_letter") for name, _ in production_tasks.calls)
