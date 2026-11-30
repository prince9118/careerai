"""Recommendations, talent search and visibility rules through the API."""

from typing import Any

import httpx
import psycopg
import pytest

from tests.conftest import API, OWNER_DSN, TEST_DB, Actors, ClientFactory, make_job, register

ME = f"{API}/candidates/me"


async def build_candidate(
    client: httpx.AsyncClient,
    *,
    title: str = "Backend Engineer",
    skills: list[dict[str, Any]] | None = None,
    discoverable: bool = True,
    status: str = "active",
    prefs: dict[str, Any] | None = None,
    country: str = "US",
) -> dict[str, Any]:
    me = await register(client, "candidate", full_name="Private Person")
    await client.patch(
        f"{ME}/profile",
        json={
            "headline": f"{title} with APIs",
            "summary": "I build backend systems.",
            "location_country": country,
            "location_city": "Austin",
            "seniority": "senior",
            "phone": "+1 555 0100",
        },
    )
    await client.post(
        f"{ME}/experiences",
        json={
            "title": title,
            "company_name": "Secret Employer Inc",
            "company_industry": "Software",
            "start_date": "2018-01-01",
            "is_current": True,
        },
    )
    await client.put(
        f"{ME}/skills",
        json=skills or [{"name": "Python", "years": 6}, {"name": "PostgreSQL", "years": 5}],
    )
    await client.put(
        f"{ME}/preferences",
        json={"desired_titles": [title], "work_modes": ["remote"], **(prefs or {})},
    )
    if discoverable:
        r = await client.put(
            f"{ME}/privacy",
            json={
                "visibility": "discoverable",
                "job_search_status": status,
                "discoverability_consent": True,
            },
        )
        assert r.status_code == 200, r.text
    return me


@pytest.fixture
async def world(actors: Actors, make_client: ClientFactory) -> dict[str, Any]:
    py_job = await make_job(
        actors.recruiter_a,
        title="Senior Backend Engineer",
        publish=True,
        seniority="senior",
        min_years=4,
        max_years=10,
        skills=[
            {"name": "Python", "min_years": 4},
            {"name": "PostgreSQL"},
            {"name": "Kubernetes", "importance": "preferred"},
        ],
    )
    fe_job = await make_job(
        actors.recruiter_b,
        title="Frontend Engineer",
        publish=True,
        description_md="Build delightful React and TypeScript interfaces for our design system.",
        skills=[{"name": "React"}, {"name": "TypeScript"}],
    )
    onsite_job = await make_job(
        actors.recruiter_b,
        title="Backend Engineer (On-site)",
        publish=True,
        work_mode="onsite",
        location_country="DE",
        location_city="Berlin",
        skills=[{"name": "Python"}],
    )
    strong, frontend, private = await make_client(), await make_client(), await make_client()
    strong_me = await build_candidate(strong, prefs={"dealbreakers": ["work_modes"]})
    fe_me = await build_candidate(
        frontend,
        title="Frontend Engineer",
        skills=[{"name": "React", "years": 5}, {"name": "TypeScript", "years": 4}],
    )
    private_me = await build_candidate(private, discoverable=False)
    return {
        "py_job": py_job,
        "fe_job": fe_job,
        "onsite_job": onsite_job,
        "strong": strong,
        "frontend": frontend,
        "private": private,
        "strong_me": strong_me,
        "fe_me": fe_me,
        "private_me": private_me,
    }


async def _cid(client: httpx.AsyncClient) -> str:
    return (await client.get(f"{API}/auth/me")).json()["candidate"]["id"]


async def test_embeddings_are_created_and_pii_free(world: dict[str, Any]) -> None:
    with psycopg.connect(f"{OWNER_DSN}/{TEST_DB}") as conn:
        cands = conn.execute(
            "SELECT count(*), min(model) FROM candidate_embeddings WHERE kind = 'profile'"
        ).fetchone()
        jobs = conn.execute("SELECT count(*) FROM job_embeddings WHERE kind = 'profile'").fetchone()
    assert cands == (3, "local-hash-v1") and jobs[0] >= 3
    from app.modules.candidates.models import CandidateProfile
    from app.modules.matching.features import candidate_texts

    text, _ = candidate_texts(
        CandidateProfile(headline="Engineer"), ["Engineer"], [], ["Python"], []
    )
    assert "Secret Employer" not in text


async def test_candidate_recommendations_rank_and_explain(world: dict[str, Any]) -> None:
    r = await world["strong"].get(f"{ME}/recommendations")
    assert r.status_code == 200, r.text
    recs = r.json()
    ids = [x["job"]["id"] for x in recs]
    assert ids[0] == world["py_job"]["id"]
    assert world["onsite_job"]["id"] not in ids  # remote-only dealbreaker gates the on-site job
    top = recs[0]["match"]
    assert top["band"] in ("strong", "good") and top["gated"] is None
    assert "Has 2 of 2 required skills" in top["highlights"]
    assert "Kubernetes (nice to have)" in top["gaps"]
    assert set(top["components"]) == {
        "semantic",
        "skills",
        "experience",
        "role",
        "location",
        "preferences",
    }

    # Per-job explanation endpoint agrees with the list.
    one = (await world["strong"].get(f"{API}/jobs/{world['py_job']['id']}/match")).json()
    assert one["score"] == top["score"]


async def test_dismissed_jobs_are_hidden(world: dict[str, Any]) -> None:
    jid = world["py_job"]["id"]
    assert (await world["strong"].post(f"{ME}/recommendations/{jid}/dismiss")).status_code == 204
    ids = [x["job"]["id"] for x in (await world["strong"].get(f"{ME}/recommendations")).json()]
    assert jid not in ids
    await world["strong"].delete(f"{ME}/recommendations/{jid}/dismiss")
    ids = [x["job"]["id"] for x in (await world["strong"].get(f"{ME}/recommendations")).json()]
    assert jid in ids


async def test_company_recommendations_respect_visibility_and_explain(
    world: dict[str, Any], actors: Actors
) -> None:
    r = await actors.recruiter_a.get(
        f"{API}/company/jobs/{world['py_job']['id']}/recommended-candidates"
    )
    assert r.status_code == 200, r.text
    recs = r.json()
    ids = [x["candidate"]["candidate_id"] for x in recs]
    assert ids[0] == await _cid(world["strong"])
    assert await _cid(world["private"]) not in ids  # private candidates never surface
    card = recs[0]["candidate"]
    assert card["access"] == "anonymous" and card["title"] == "Backend Engineer"
    assert card["top_skills"][:2] == ["Python", "PostgreSQL"]
    assert "Missing" not in str(recs[0]["match"]["highlights"])
    raw = r.text
    for pii in ("Private Person", "Secret Employer", "555 0100", "Austin", "@example.com"):
        assert pii not in raw

    # Other companies cannot get recommendations for this job.
    assert (
        await actors.recruiter_b.get(
            f"{API}/company/jobs/{world['py_job']['id']}/recommended-candidates"
        )
    ).status_code == 404


async def test_candidate_dealbreakers_apply_on_the_company_side(
    world: dict[str, Any], actors: Actors
) -> None:
    recs = (
        await actors.recruiter_b.get(
            f"{API}/company/jobs/{world['onsite_job']['id']}/recommended-candidates"
        )
    ).json()
    assert await _cid(world["strong"]) not in [x["candidate"]["candidate_id"] for x in recs]


async def test_blocked_and_not_looking_candidates_are_invisible(
    world: dict[str, Any], actors: Actors
) -> None:
    strong_id = await _cid(world["strong"])
    await world["strong"].post(
        f"{ME}/blocked-companies", json={"company_slug": actors.company_a["slug"]}
    )
    recs = (
        await actors.recruiter_a.get(
            f"{API}/company/jobs/{world['py_job']['id']}/recommended-candidates"
        )
    ).json()
    assert strong_id not in [x["candidate"]["candidate_id"] for x in recs]
    assert (
        await actors.recruiter_a.get(f"{API}/company/candidates/{strong_id}")
    ).status_code == 404
    # Company B is not blocked and still sees them.
    assert (
        await actors.recruiter_b.get(f"{API}/company/candidates/{strong_id}")
    ).status_code == 200

    fe_id = await _cid(world["frontend"])
    await world["frontend"].put(
        f"{ME}/privacy", json={"visibility": "discoverable", "job_search_status": "not_looking"}
    )
    assert (await actors.recruiter_b.get(f"{API}/company/candidates/{fe_id}")).status_code == 404


async def test_candidate_view_is_anonymised(world: dict[str, Any], actors: Actors) -> None:
    cid = await _cid(world["strong"])
    r = await actors.recruiter_a.get(f"{API}/company/candidates/{cid}")
    assert r.status_code == 200
    v = r.json()
    assert {s["name"] for s in v["skills"]} == {"Python", "PostgreSQL"}
    assert v["recent_roles"][0]["industry"] == "Software"
    for pii in ("Private Person", "Secret Employer", "555 0100", "Austin"):
        assert pii not in r.text
    assert (
        await actors.recruiter_a.get(f"{API}/company/candidates/{await _cid(world['private'])}")
    ).status_code == 404


async def test_talent_search_filters_and_semantic_query(
    world: dict[str, Any], actors: Actors
) -> None:
    search = f"{API}/company/talent/search"
    r = await actors.recruiter_a.post(search, json={"skills": ["react"]})
    assert [c["candidate_id"] for c in r.json()] == [await _cid(world["frontend"])]
    r = await actors.recruiter_a.post(
        search, json={"skills": ["Python", "postgres"], "country": "us"}
    )
    assert [c["candidate_id"] for c in r.json()] == [await _cid(world["strong"])]
    assert (
        await actors.recruiter_a.post(search, json={"skills": ["Nonexistent Skill"]})
    ).json() == []
    r = await actors.recruiter_a.post(
        search, json={"query": "react typescript frontend interfaces"}
    )
    results = r.json()
    assert results[0]["candidate_id"] == await _cid(world["frontend"])
    assert results[0]["match"]["score"] >= results[-1]["match"]["score"]
    # Job-scoped search uses the matching engine.
    r = await actors.recruiter_a.post(search, json={"job_id": world["py_job"]["id"]})
    assert (
        r.json()[0]["candidate_id"] == await _cid(world["strong"]) and r.json()[0]["match"]["band"]
    )
    # Candidates are never returned to candidates.
    assert (await world["strong"].post(search, json={})).status_code == 403


async def test_hybrid_job_search(world: dict[str, Any], actors: Actors) -> None:
    r = await actors.anon.get(f"{API}/jobs", params={"q": "react interfaces"})
    ids = [j["id"] for j in r.json()["items"]]
    assert ids[0] == world["fe_job"]["id"]
    r = await actors.anon.get(f"{API}/jobs", params={"q": "python backend", "work_mode": "remote"})
    ids = [j["id"] for j in r.json()["items"]]
    assert world["py_job"]["id"] in ids and world["onsite_job"]["id"] not in ids


async def test_skill_gap_analysis(world: dict[str, Any]) -> None:
    r = await world["strong"].get(f"{ME}/skill-gap")
    assert r.status_code == 200
    report = r.json()
    gaps = {g["skill"]: g for g in report["gaps"]}
    assert "Kubernetes" in gaps and gaps["Kubernetes"]["importance"] == "preferred"
    assert "React" in gaps  # the frontend job needs it
    unlocked = gaps["Kubernetes"]["jobs_unlocked"]
    assert unlocked and unlocked[0]["score_after"] > unlocked[0]["score_before"]
    one = (
        await world["strong"].get(f"{ME}/skill-gap", params={"job_id": world["fe_job"]["id"]})
    ).json()
    assert one["scope"] == "job" and {g["skill"] for g in one["gaps"]} == {"React", "TypeScript"}


async def test_recommendations_are_logged(world: dict[str, Any], actors: Actors) -> None:
    await world["strong"].get(f"{ME}/recommendations")
    await actors.recruiter_a.get(
        f"{API}/company/jobs/{world['py_job']['id']}/recommended-candidates"
    )
    with psycopg.connect(f"{OWNER_DSN}/{TEST_DB}") as conn:
        rows = dict(
            conn.execute(
                "SELECT direction, count(*) FROM recommendation_logs GROUP BY direction"
            ).fetchall()
        )
    assert rows.get("candidate_to_job", 0) >= 1 and rows.get("company_to_candidate", 0) >= 1


async def test_rls_blocks_company_reads_of_private_candidates(
    world: dict[str, Any], actors: Actors
) -> None:
    import uuid

    from sqlalchemy import func, select

    from app.core.db import SessionLocal, set_rls
    from app.modules.candidates.models import CandidateProfile, CandidateSkill, Resume

    async with SessionLocal() as db:
        await set_rls(db, company_id=uuid.UUID(actors.company_a["id"]))
        visible = set((await db.scalars(select(CandidateProfile.id))).all())
        resumes = await db.scalar(select(func.count()).select_from(Resume))
        skills_owners = set((await db.scalars(select(CandidateSkill.candidate_id))).all())
    private_id = uuid.UUID(await _cid(world["private"]))
    assert private_id not in visible and private_id not in skills_owners
    assert len(visible) == 2
    assert resumes == 0  # resumes are never readable by companies (until access grants)


async def test_matches_explain_themselves_and_set_aside_shows_the_broken_rule(
    actors: Actors, make_client: ClientFactory
) -> None:
    remote = await make_job(
        actors.recruiter_a,
        title="Senior Backend Engineer",
        publish=True,
        min_years=4,
        max_years=10,
        skills=[
            {"name": "Python"},
            {"name": "Kubernetes"},
            {"name": "PostgreSQL", "importance": "preferred"},
        ],
    )
    onsite = await make_job(
        actors.recruiter_a, title="Backend Engineer", publish=True, work_mode="onsite"
    )
    cand = await make_client()
    await build_candidate(cand, prefs={"dealbreakers": ["work_modes"]})

    recs = (await cand.get(f"{ME}/recommendations")).json()
    by_id = {r["job"]["id"]: r["match"] for r in recs}
    assert onsite["id"] not in by_id  # breaks the remote-only rule
    d = by_id[remote["id"]]["detail"]
    fits = " ".join(p["text"] for p in d["fits"])
    missing = " ".join(p["text"] for p in d["missing"])
    assert "Python" in fits and "Kubernetes is required" in missing
    python = next(p for p in d["fits"] if "Python" in p["text"])
    assert python["source"] == "profile" and python["quote"] == "Python, 6 yrs"

    ruled = (await cand.get(f"{ME}/recommendations/set-aside")).json()
    assert [r["job"]["id"] for r in ruled] == [onsite["id"]]
    assert ruled[0]["match"]["gated"] == "dealbreaker:work_mode"
    assert ruled[0]["match"]["gated_reason"] == "The role is onsite; you only want remote."


async def test_recruiter_shortlist_explains_fit_checks_and_appeal(
    actors: Actors, make_client: ClientFactory
) -> None:
    job = await make_job(
        actors.recruiter_a,
        title="Backend Engineer",
        publish=True,
        skills=[{"name": "Python"}, {"name": "Kubernetes"}],
    )
    cand = await make_client()
    await build_candidate(cand)  # remote, desired title "Backend Engineer"
    recs = (
        await actors.recruiter_a.get(f"{API}/company/jobs/{job['id']}/recommended-candidates")
    ).json()
    assert recs
    d = recs[0]["match"]["detail"]
    assert set(d) == {"fits", "check", "appeal"}
    assert any("They list Python" in p["text"] for p in d["fits"])
    assert any("Check whether they've used Kubernetes" in p["text"] for p in d["check"])
    appeal = " ".join(p["text"] for p in d["appeal"])
    assert "title is one they say they want" in appeal and "remote" in appeal
    # Anonymised: nothing identifying in any point.
    blob = str(d)
    for secret in ("Private Person", "Secret Employer", "Austin", "+1 555"):
        assert secret not in blob
