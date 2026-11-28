"""Pure scoring-engine tests (no database)."""

import pytest

from app.core.enums import Seniority
from app.modules.matching import engine
from app.modules.matching.engine import CandidateFeatures, JobFeatures, JobRequirement, SkillRef

PY = SkillRef(1, "Python")
FASTAPI = SkillRef(2, "FastAPI", parent_id=1)
PG = SkillRef(3, "PostgreSQL")
K8S = SkillRef(4, "Kubernetes")
GO = SkillRef(5, "Go")


def cand(**kw: object) -> CandidateFeatures:
    base: dict[str, object] = {
        "candidate_id": "c1",
        "skills": {PY.id: (PY, 6.0), PG.id: (PG, None)},
        "total_years": 6,
        "seniority": Seniority.senior,
        "desired_titles": ["Backend Engineer"],
        "country": "US",
        "work_modes": ["remote"],
    }
    base.update(kw)
    return CandidateFeatures(**base)  # type: ignore[arg-type]


def job(**kw: object) -> JobFeatures:
    base: dict[str, object] = {
        "job_id": "j1",
        "company_id": "co1",
        "title": "Senior Backend Engineer",
        "requirements": [
            JobRequirement(PY, "required", 4),
            JobRequirement(PG, "required"),
            JobRequirement(K8S, "preferred"),
        ],
        "min_years": 4,
        "max_years": 8,
        "seniority": Seniority.senior,
        "work_mode": "remote",
    }
    base.update(kw)
    return JobFeatures(**base)  # type: ignore[arg-type]


def test_weights_sum_to_one_per_direction() -> None:
    for w in engine.WEIGHTS.values():
        assert sum(w.values()) == pytest.approx(1.0)


def test_skills_component_credit_rules() -> None:
    s = engine.skills_component(cand(), job())
    assert s["matched"] == ["Python", "PostgreSQL"]
    assert s["missing_preferred"] == ["Kubernetes"]
    # PG has unknown years but no min_years -> full credit; K8s preferred missing.
    assert s["score"] == pytest.approx((1 + 1 + 0) / (2 + 0.5))

    # Too few years: partial credit proportional to years.
    s = engine.skills_component(
        cand(skills={PY.id: (PY, 2.0)}), job(requirements=[JobRequirement(PY, "required", 4)])
    )
    assert s["score"] == pytest.approx(0.5) and s["partial"][0]["via"] == "2 years of 4 years"

    # Related skill: FastAPI (child of Python) earns half credit for a Python requirement.
    s = engine.skills_component(
        cand(skills={FASTAPI.id: (FASTAPI, 3.0)}),
        job(requirements=[JobRequirement(PY, "required")]),
    )
    assert s["score"] == pytest.approx(0.5) and s["partial"][0]["via"] == "FastAPI"
    # ...and the other way round.
    s = engine.skills_component(cand(), job(requirements=[JobRequirement(FASTAPI, "required")]))
    assert s["score"] == pytest.approx(0.5)


def test_experience_component() -> None:
    assert engine.experience_component(cand(total_years=6), job())["score"] == 1.0
    assert engine.experience_component(cand(total_years=2), job())["score"] == pytest.approx(0.5)
    assert engine.experience_component(cand(total_years=20), job())["score"] == pytest.approx(0.7)
    assert (
        engine.experience_component(cand(total_years=3), job(min_years=None, max_years=None))[
            "score"
        ]
        == 0.8
    )


def test_location_component() -> None:
    assert engine.location_component(cand(), job())["score"] == 1.0
    onsite_berlin = job(work_mode="onsite", country="DE", city="Berlin")
    assert engine.location_component(cand(), onsite_berlin)["score"] == 0.0
    assert (
        engine.location_component(cand(willing_to_relocate=True, work_modes=[]), onsite_berlin)[
            "score"
        ]
        == 0.6
    )
    same = engine.location_component(
        cand(country="DE", city="Berlin", work_modes=["onsite"]), onsite_berlin
    )
    assert same["score"] == 1.0


def test_preferences_component() -> None:
    p = engine.preferences_component(cand(min_salary=150000), job(salary_max=160000))
    assert p["details"][0]["fit"] == "match"
    p = engine.preferences_component(cand(min_salary=150000), job(salary_max=100000))
    assert p["details"][0]["fit"] == "mismatch"
    p = engine.preferences_component(
        cand(min_salary=150000, salary_currency="EUR"), job(salary_max=100)
    )
    assert p["details"][0]["fit"] == "unknown"  # different currency is not comparable
    p = engine.preferences_component(
        cand(industries_exclude=["Gambling"]), job(company_industry="gambling")
    )
    assert any(d["name"] == "industry" and d["fit"] == "mismatch" for d in p["details"])


@pytest.mark.parametrize(
    ("c_kw", "j_kw", "reason"),
    [
        (
            {"dealbreakers": ["work_modes"], "work_modes": ["remote"]},
            {"work_mode": "onsite"},
            "dealbreaker:work_mode",
        ),
        (
            {"dealbreakers": ["min_salary"], "min_salary": 200000},
            {"salary_max": 150000},
            "dealbreaker:salary",
        ),
        (
            {"dealbreakers": ["employment_types"], "employment_types": ["contract"]},
            {},
            "dealbreaker:employment_type",
        ),
        (
            {"dealbreakers": ["industries_exclude"], "industries_exclude": ["Crypto"]},
            {"company_industry": "Crypto"},
            "dealbreaker:industry",
        ),
        (
            {"dealbreakers": ["preferred_locations"], "preferred_countries": ["US"]},
            {"work_mode": "onsite", "country": "DE"},
            "dealbreaker:location",
        ),
        ({"blocked_company_ids": {"co1"}}, {}, "company_blocked"),
        ({}, {"published": False}, "job_not_published"),
    ],
)
def test_gates_apply_in_both_directions(c_kw: dict, j_kw: dict, reason: str) -> None:  # type: ignore[type-arg]
    for direction in ("candidate_to_job", "company_to_candidate"):
        m = engine.score(cand(**c_kw), job(**j_kw), direction)  # type: ignore[arg-type]
        assert m.gated == reason and m.score == 0.0 and m.band == "excluded"


def test_preferences_without_dealbreaker_only_lower_the_score() -> None:
    soft = engine.score(
        cand(work_modes=["remote"]), job(work_mode="onsite", country="US"), "candidate_to_job"
    )
    assert soft.gated is None and soft.score > 0


def test_dismissal_only_gates_candidate_direction() -> None:
    c = cand(dismissed_job_ids={"j1"})
    assert engine.score(c, job(), "candidate_to_job").gated == "dismissed"
    assert engine.score(c, job(), "company_to_candidate").gated is None


def test_directions_weigh_components_differently() -> None:
    # Strong on skills, weak on location: the company direction (skills-heavy) scores higher.
    c = cand(work_modes=["onsite"], country="FR")
    j = job(work_mode="onsite", country="US")
    c2j = engine.score(c, j, "candidate_to_job").score
    co2c = engine.score(c, j, "company_to_candidate").score
    assert co2c > c2j


def test_explanations_are_faithful_to_components() -> None:
    m = engine.score(cand(), job(), "candidate_to_job")
    assert "Has 2 of 2 required skills" in m.highlights
    assert "Kubernetes (nice to have)" in m.gaps
    for g in m.gaps:
        skill = g.split(" (")[0]
        all_skills = {r.skill.name for r in job().requirements}
        assert skill in all_skills or not any(s in g for s in ("Python", "Go"))


def test_ranking_prefers_better_skill_coverage() -> None:
    strong = cand(skills={PY.id: (PY, 6.0), PG.id: (PG, 5.0), K8S.id: (K8S, 2.0)})
    weak = cand(skills={GO.id: (GO, 6.0)})
    assert (
        engine.score(strong, job(), "company_to_candidate").score
        > engine.score(weak, job(), "company_to_candidate").score
    )


def test_counterfactual_skill() -> None:
    c = cand(skills={PY.id: (PY, 6.0)})
    before = engine.score(c, job(), "candidate_to_job").score
    after = engine.score(engine.with_extra_skill(c, PG), job(), "candidate_to_job").score
    assert after > before
    assert PG.id not in c.skills  # original untouched
