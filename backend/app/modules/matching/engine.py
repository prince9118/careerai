"""Two-way matching engine: one scoring framework, direction-specific weights and gates.

    score(c, j, d) = gate_d(c, j) * sum_k w[d][k] * f_k(c, j)      f_k in [0, 1]

Everything here is a pure function over feature dataclasses: deterministic, explainable and
unit-testable. LLMs never decide a score (so a resume cannot talk its way up the ranking);
they only help produce the features (parsing, extraction, embeddings).
"""

import math
from dataclasses import dataclass, field, replace
from typing import Literal, cast

from app.core.enums import SENIORITY_LEVEL, Seniority

Direction = Literal["candidate_to_job", "company_to_candidate"]
RANKING_VERSION = "rank-v1"

WEIGHTS: dict[str, dict[str, float]] = {
    "candidate_to_job": {
        "semantic": 0.20,
        "skills": 0.25,
        "experience": 0.10,
        "role": 0.15,
        "location": 0.15,
        "preferences": 0.15,
    },
    "company_to_candidate": {
        "semantic": 0.15,
        "skills": 0.35,
        "experience": 0.20,
        "role": 0.15,
        "location": 0.05,
        "preferences": 0.10,
    },
}

# Cosine ranges that map to 0..1 per embedding model (local hashing vectors are sparser).
SEMANTIC_RANGE: dict[str, tuple[float, float]] = {"local-hash-v1": (0.0, 0.45)}
DEFAULT_SEMANTIC_RANGE = (0.15, 0.6)

BANDS = [(0.75, "strong"), (0.6, "good"), (0.45, "fair"), (0.0, "weak")]
RELATED_CREDIT = 0.5
UNKNOWN_YEARS_CREDIT = 0.85


@dataclass(frozen=True)
class SkillRef:
    id: int
    name: str
    parent_id: int | None = None


@dataclass
class CandidateFeatures:
    candidate_id: str
    skills: dict[int, tuple[SkillRef, float | None]]  # skill_id -> (skill, years)
    total_years: float = 0.0
    seniority: Seniority | None = None
    desired_titles: list[str] = field(default_factory=list)
    recent_titles: list[str] = field(default_factory=list)
    country: str | None = None
    city: str | None = None
    work_modes: list[str] = field(default_factory=list)
    preferred_countries: list[str] = field(default_factory=list)
    willing_to_relocate: bool = False
    min_salary: int | None = None
    salary_currency: str = "USD"
    salary_period: str = "year"
    employment_types: list[str] = field(default_factory=list)
    industries_include: list[str] = field(default_factory=list)
    industries_exclude: list[str] = field(default_factory=list)
    dealbreakers: list[str] = field(default_factory=list)
    blocked_company_ids: set[str] = field(default_factory=set)
    dismissed_job_ids: set[str] = field(default_factory=set)
    profile_vec: list[float] | None = None
    titles_vec: list[float] | None = None
    embedding_model: str | None = None


@dataclass
class JobRequirement:
    skill: SkillRef
    importance: Literal["required", "preferred"]
    min_years: float | None = None


@dataclass
class JobFeatures:
    job_id: str
    company_id: str
    title: str
    requirements: list[JobRequirement]
    company_industry: str | None = None
    min_years: float | None = None
    max_years: float | None = None
    seniority: Seniority | None = None
    work_mode: str = "onsite"
    country: str | None = None
    city: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str = "USD"
    salary_period: str = "year"
    employment_type: str = "full_time"
    published: bool = True
    profile_vec: list[float] | None = None
    titles_vec: list[float] | None = None
    embedding_model: str | None = None
    # Every space the job is embedded in: model -> (profile, titles). Jobs keep a local vector
    # plus the provider's, so candidates embedded either way remain comparable.
    vectors: dict[str, tuple[list[float] | None, list[float] | None]] = field(default_factory=dict)

    def profile_vec_for(self, model: str | None) -> list[float] | None:
        if model is not None and model in self.vectors:
            return self.vectors[model][0]
        return self.profile_vec if model == self.embedding_model else None


@dataclass
class Match:
    score: float
    band: str
    direction: Direction
    gated: str | None  # reason the pair is excluded, if any
    components: dict[str, dict[str, object]]
    highlights: list[str]
    gaps: list[str]
    ranking_version: str = RANKING_VERSION
    rerank: dict[str, object] | None = None  # {"score", "reason", "engine_score"} when reranked
    # The match explained point by point, each with its evidence (see detail()).
    detail: dict[str, list[dict[str, str]]] = field(default_factory=dict)
    gated_reason: str | None = None  # the broken rule, in words, when gated


# ------------------------------------------------------------------ helpers


def _cos(a: list[float] | None, b: list[float] | None) -> float | None:
    if a is None or b is None or len(a) != len(b):
        return None
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def _rescale(v: float, lo: float, hi: float) -> float:
    return max(0.0, min(1.0, (v - lo) / (hi - lo)))


def band(score: float) -> str:
    return next(name for threshold, name in BANDS if score >= threshold)


def _years(v: float) -> str:
    return f"{v:g} year{'s' if v != 1 else ''}"


# ------------------------------------------------------------------ components


def skills_component(c: CandidateFeatures, j: JobFeatures) -> dict[str, object]:
    req = [r for r in j.requirements if r.importance == "required"]
    pref = [r for r in j.requirements if r.importance == "preferred"]
    if not req and not pref:
        return {
            "score": 0.5,
            "matched": [],
            "partial": [],
            "missing_required": [],
            "missing_preferred": [],
            "note": "No skill requirements set",
        }
    cand_by_id = c.skills
    children: dict[int, list[SkillRef]] = {}
    for skill, _ in cand_by_id.values():
        if skill.parent_id is not None:
            children.setdefault(skill.parent_id, []).append(skill)

    matched: list[str] = []
    partial: list[dict[str, str]] = []
    missing_req: list[str] = []
    missing_pref: list[str] = []

    def credit(r: JobRequirement) -> float:
        hit = cand_by_id.get(r.skill.id)
        if hit is not None:
            years = hit[1]
            if r.min_years:
                if years is None:
                    matched.append(r.skill.name)
                    return UNKNOWN_YEARS_CREDIT
                if years < r.min_years:
                    partial.append(
                        {"skill": r.skill.name, "via": f"{_years(years)} of {_years(r.min_years)}"}
                    )
                    return max(0.4, years / r.min_years)
            matched.append(r.skill.name)
            return 1.0
        # Related skill: candidate has a child (FastAPI for Python) or the parent.
        if r.skill.id in children:
            partial.append({"skill": r.skill.name, "via": children[r.skill.id][0].name})
            return RELATED_CREDIT
        if r.skill.parent_id is not None and r.skill.parent_id in cand_by_id:
            partial.append({"skill": r.skill.name, "via": cand_by_id[r.skill.parent_id][0].name})
            return RELATED_CREDIT
        (missing_req if r.importance == "required" else missing_pref).append(r.skill.name)
        return 0.0

    got = sum(credit(r) for r in req) + 0.5 * sum(credit(r) for r in pref)
    total = len(req) + 0.5 * len(pref)
    return {
        "score": round(got / total, 4),
        "matched": matched,
        "partial": partial,
        "missing_required": missing_req,
        "missing_preferred": missing_pref,
        "required_total": len(req),
    }


def experience_component(c: CandidateFeatures, j: JobFeatures) -> dict[str, object]:
    y = c.total_years
    lo, hi = j.min_years, j.max_years
    if lo is None and hi is None:
        s = 0.8 if y > 0 else 0.5
    elif lo is not None and y < lo:
        s = max(0.0, 1 - (lo - y) / max(lo, 1.0))
    elif hi is not None and y > hi + 3:
        s = max(0.7, 1 - 0.05 * (y - hi - 3))
    else:
        s = 1.0
    return {"score": round(s, 4), "candidate_years": y, "required_min": lo, "required_max": hi}


def _semantic_range(model: str | None) -> tuple[float, float]:
    return SEMANTIC_RANGE.get(model or "", DEFAULT_SEMANTIC_RANGE)


def semantic_component(c: CandidateFeatures, j: JobFeatures) -> dict[str, object]:
    # Compare in the candidate's embedding space; neutral if the job has no vector there.
    sim = _cos(c.profile_vec, j.profile_vec_for(c.embedding_model))
    if sim is None:
        return {"score": 0.5, "similarity": None}
    lo, hi = _semantic_range(c.embedding_model)
    return {"score": round(_rescale(sim, lo, hi), 4), "similarity": round(sim, 4)}


def role_component(c: CandidateFeatures, j: JobFeatures) -> dict[str, object]:
    title_sim = None
    if c.embedding_model == j.embedding_model:
        title_sim = _cos(c.titles_vec, j.titles_vec)
    lo, hi = _semantic_range(j.embedding_model)
    title_score = _rescale(title_sim, lo, hi) if title_sim is not None else _title_overlap(c, j)
    if c.seniority and j.seniority:
        gap = abs(SENIORITY_LEVEL[c.seniority] - SENIORITY_LEVEL[j.seniority])
        seniority_score = 1 - min(gap, 3) / 3
        reason = (
            "Seniority matches"
            if gap == 0
            else f"Seniority {c.seniority.value} vs {j.seniority.value}"
        )
    else:
        seniority_score, reason = 0.6, "Seniority not specified"
    s = 0.7 * title_score + 0.3 * seniority_score
    return {"score": round(s, 4), "title_similarity": round(title_score, 4), "reason": reason}


def _title_overlap(c: CandidateFeatures, j: JobFeatures) -> float:
    job_words = {w for w in j.title.lower().split() if len(w) > 2}
    best = 0.0
    for t in c.desired_titles + c.recent_titles:
        words = {w for w in t.lower().split() if len(w) > 2}
        if words and job_words:
            best = max(best, len(words & job_words) / len(job_words))
    return best if (c.desired_titles or c.recent_titles) else 0.5


def location_component(c: CandidateFeatures, j: JobFeatures) -> dict[str, object]:
    modes = set(c.work_modes)
    if j.work_mode == "remote":
        if not modes or "remote" in modes:
            return {"score": 1.0, "reason": "Remote role"}
        return {"score": 0.6, "reason": "Remote role; candidate prefers on-site or hybrid"}
    mode_penalty = 0.5 if modes and j.work_mode not in modes else 1.0
    countries = {x for x in [c.country, *c.preferred_countries] if x}
    if not j.country or not countries:
        return {"score": round(0.5 * mode_penalty, 4), "reason": "Location not specified"}
    if j.country in countries:
        same_city = not j.city or not c.city or j.city.lower() == (c.city or "").lower()
        s = 1.0 if same_city else (0.75 if c.willing_to_relocate else 0.5)
        reason = "Same city" if same_city and j.city else f"Same country ({j.country})"
    else:
        s, reason = (
            (0.6, "Open to relocating") if c.willing_to_relocate else (0.0, "Different country")
        )
    return {"score": round(s * mode_penalty, 4), "reason": reason}


def _comparable_salary(c: CandidateFeatures, j: JobFeatures) -> bool:
    return (
        c.min_salary is not None
        and j.salary_max is not None
        and (c.salary_currency == j.salary_currency and c.salary_period == j.salary_period)
    )


def preferences_component(c: CandidateFeatures, j: JobFeatures) -> dict[str, object]:
    details: list[dict[str, str]] = []
    scores: list[float] = []
    if _comparable_salary(c, j):
        assert c.min_salary is not None and j.salary_max is not None
        if j.salary_max >= c.min_salary:
            scores.append(1.0)
            details.append(
                {"name": "salary", "fit": "match", "reason": "Salary range meets expectation"}
            )
        elif j.salary_max >= 0.9 * c.min_salary:
            scores.append(0.5)
            details.append(
                {"name": "salary", "fit": "partial", "reason": "Salary slightly below expectation"}
            )
        else:
            scores.append(0.0)
            details.append(
                {"name": "salary", "fit": "mismatch", "reason": "Salary below expectation"}
            )
    else:
        scores.append(0.5)
        details.append({"name": "salary", "fit": "unknown", "reason": "Salary not comparable"})
    if not c.employment_types or j.employment_type in c.employment_types:
        scores.append(1.0)
        details.append(
            {
                "name": "employment_type",
                "fit": "match",
                "reason": j.employment_type.replace("_", "-"),
            }
        )
    else:
        scores.append(0.0)
        details.append(
            {"name": "employment_type", "fit": "mismatch", "reason": "Different employment type"}
        )
    ind = (j.company_industry or "").lower()
    if ind and ind in {i.lower() for i in c.industries_exclude}:
        scores.append(0.0)
        details.append(
            {
                "name": "industry",
                "fit": "mismatch",
                "reason": f"Excluded industry ({j.company_industry})",
            }
        )
    elif ind and ind in {i.lower() for i in c.industries_include}:
        scores.append(1.0)
        details.append(
            {
                "name": "industry",
                "fit": "match",
                "reason": f"Preferred industry ({j.company_industry})",
            }
        )
    else:
        scores.append(0.7)
    return {"score": round(sum(scores) / len(scores), 4), "details": details}


# ------------------------------------------------------------------ gates


def gate(c: CandidateFeatures, j: JobFeatures, direction: Direction) -> str | None:
    """Hard filters. Candidate dealbreakers apply in both directions."""
    if not j.published:
        return "job_not_published"
    if j.company_id in c.blocked_company_ids:
        return "company_blocked"
    if direction == "candidate_to_job" and j.job_id in c.dismissed_job_ids:
        return "dismissed"
    db = set(c.dealbreakers)
    if "work_modes" in db and c.work_modes and j.work_mode not in c.work_modes:
        return "dealbreaker:work_mode"
    if "min_salary" in db and _comparable_salary(c, j):
        assert c.min_salary is not None and j.salary_max is not None
        if j.salary_max < c.min_salary:
            return "dealbreaker:salary"
    if (
        "employment_types" in db
        and c.employment_types
        and j.employment_type not in c.employment_types
    ):
        return "dealbreaker:employment_type"
    if (
        "industries_exclude" in db
        and j.company_industry
        and j.company_industry.lower() in {i.lower() for i in c.industries_exclude}
    ):
        return "dealbreaker:industry"
    if (
        "preferred_locations" in db
        and j.work_mode != "remote"
        and c.preferred_countries
        and j.country
        and j.country not in c.preferred_countries
        and not c.willing_to_relocate
    ):
        return "dealbreaker:location"
    return None


# ------------------------------------------------------------------ score + explanation


def score(c: CandidateFeatures, j: JobFeatures, direction: Direction) -> Match:
    comps = {
        "semantic": semantic_component(c, j),
        "skills": skills_component(c, j),
        "experience": experience_component(c, j),
        "role": role_component(c, j),
        "location": location_component(c, j),
        "preferences": preferences_component(c, j),
    }
    weights = WEIGHTS[direction]
    for k, comp in comps.items():
        comp["weight"] = weights[k]
    total = 0.0
    for k, w in weights.items():
        total += w * float(cast(float, comps[k]["score"]))
    gated = gate(c, j, direction)
    final = 0.0 if gated else round(total, 4)
    highlights, gaps = explain(comps, direction)
    return Match(
        final,
        "excluded" if gated else band(final),
        direction,
        gated,
        comps,
        highlights,
        gaps,
        detail=detail(comps, c, j, direction),
        gated_reason=gate_reason(gated, c, j) if gated else None,
    )


def ungated_total(m: Match) -> float:
    """The weighted score a gated pair would have had (to rank what was set aside)."""
    return round(
        sum(
            float(cast(float, c["score"])) * float(cast(float, c["weight"]))
            for c in m.components.values()
        ),
        4,
    )


def _point(text: str, source: str | None = None, quote: str | None = None) -> dict[str, str]:
    out = {"text": text}
    if source and quote:
        out["source"], out["quote"] = source, quote
    return out


def _money(n: int, currency: str) -> str:
    return f"{n:,} {currency}"


def detail(
    comps: dict[str, dict[str, object]], c: CandidateFeatures, j: JobFeatures, direction: Direction
) -> dict[str, list[dict[str, str]]]:
    """The match explained point by point, each point traceable to data.
    Candidate side: why it fits, what might be missing, what to check before applying.
    Company side: why they fit, what to check with them, why the role might appeal to them.
    `source` says where the evidence comes from ("profile" or "posting")."""
    if direction == "company_to_candidate":
        return _recruiter_detail(comps, c, j)
    you = "You" if direction == "candidate_to_job" else "They"
    your = "your" if direction == "candidate_to_job" else "their"
    years = {s.name: y for s, y in c.skills.values()}
    sk = comps["skills"]
    fits: list[dict[str, str]] = []
    missing: list[dict[str, str]] = []
    check: list[dict[str, str]] = []

    for name in cast(list[str], sk.get("matched", []))[:4]:
        y = years.get(name)
        quote = f"{name}, {y:g} yrs" if y else name
        fits.append(_point(f"{you} list {name}, which the role asks for.", "profile", quote))
    ex = comps["experience"]
    lo, hi = ex.get("required_min"), ex.get("required_max")
    cy = float(cast(float, ex.get("candidate_years") or 0))
    if lo is not None or hi is not None:
        rng = (
            f"{lo:g}\u2013{hi:g} years"
            if lo is not None and hi is not None
            else f"{(lo or 0):g}+ years"
        )
        if float(cast(float, ex["score"])) >= 0.8:
            fits.append(_point(f"{cy:g} years of experience fits the {rng} asked.", "posting", rng))
        else:
            missing.append(
                _point(f"The role asks for {rng}; {your} profile shows {cy:g}.", "posting", rng)
            )
    loc = comps["location"]
    if float(cast(float, loc["score"])) >= 0.75:
        fits.append(_point(str(loc["reason"]) + "."))
    elif loc.get("reason") == "Location not specified":
        check.append(_point("The posting doesn't say where the role is based."))
    elif float(cast(float, loc["score"])) <= 0.4:
        missing.append(_point(str(loc["reason"]) + "."))
    role = comps["role"]
    if float(cast(float, role["score"])) >= 0.7 and c.recent_titles:
        fits.append(
            _point(f"{you}'ve worked as {c.recent_titles[0]}.", "profile", c.recent_titles[0])
        )

    for name in cast(list[str], sk.get("missing_required", [])):
        missing.append(
            _point(
                f"{name} is required, and {your} profile doesn't list it.",
                "posting",
                f"Required: {name}",
            )
        )
    for p in cast(list[dict[str, str]], sk.get("partial", [])):
        missing.append(
            _point(
                f"{p['skill']} is asked for; {you.lower()} have {p['via']}, a related skill.",
                "profile",
                p["via"],
            )
        )
    for name in cast(list[str], sk.get("missing_preferred", [])):
        missing.append(
            _point(
                f"{name} is a nice-to-have that {your} profile doesn't list.",
                "posting",
                f"Nice to have: {name}",
            )
        )

    for d in cast(list[dict[str, str]], comps["preferences"].get("details", [])):
        if d["fit"] == "match" and d["name"] != "employment_type":
            fits.append(_point(d["reason"] + "."))
        elif d["fit"] == "mismatch":
            missing.append(_point(d["reason"] + "."))
        elif d["fit"] == "unknown" and d["name"] == "salary" and c.min_salary:
            check.append(
                _point(
                    f"Pay isn't stated; {your} minimum is "
                    f"{_money(c.min_salary, c.salary_currency)} a {c.salary_period}."
                )
            )
    if not j.requirements:
        check.append(
            _point("The posting lists no specific skills; read the description for what matters.")
        )
    if direction == "candidate_to_job" and c.work_modes and j.work_mode not in c.work_modes:
        check.append(
            _point(f"The role is {j.work_mode}; {your} preference is {', '.join(c.work_modes)}.")
        )
    return {"fits": fits[:6], "missing": missing[:6], "check": check[:4]}


def _recruiter_detail(
    comps: dict[str, dict[str, object]], c: CandidateFeatures, j: JobFeatures
) -> dict[str, list[dict[str, str]]]:
    """For a recruiter's shortlist: evidence of fit, what to verify, and why the role suits
    what the candidate said they want. Built from anonymised fields only."""
    years = {s.name: y for s, y in c.skills.values()}
    sk = comps["skills"]
    fits: list[dict[str, str]] = []
    check: list[dict[str, str]] = []
    appeal: list[dict[str, str]] = []

    for name in cast(list[str], sk.get("matched", []))[:4]:
        y = years.get(name)
        quote = f"{name}, {y:g} yrs" if y else name
        fits.append(_point(f"They list {name}, which the role needs.", "profile", quote))
    ex = comps["experience"]
    lo, hi = ex.get("required_min"), ex.get("required_max")
    cy = float(cast(float, ex.get("candidate_years") or 0))
    if lo is not None or hi is not None:
        rng = (
            f"{lo:g}\u2013{hi:g} years"
            if lo is not None and hi is not None
            else f"{(lo or 0):g}+ years"
        )
        if float(cast(float, ex["score"])) >= 0.8:
            fits.append(
                _point(
                    f"{cy:g} years of experience, inside the {rng} you asked for.", "posting", rng
                )
            )
        else:
            check.append(
                _point(f"You asked for {rng}; their profile shows {cy:g}.", "posting", rng)
            )
    if float(cast(float, comps["role"]["score"])) >= 0.7 and c.recent_titles:
        fits.append(
            _point(f"They've worked as {c.recent_titles[0]}.", "profile", c.recent_titles[0])
        )

    for name in cast(list[str], sk.get("missing_required", [])):
        check.append(
            _point(
                f"Check whether they've used {name}; it isn't on their profile.",
                "posting",
                f"Required: {name}",
            )
        )
    for p in cast(list[dict[str, str]], sk.get("partial", [])):
        check.append(
            _point(f"Ask how their {p['via']} carries over to {p['skill']}.", "profile", p["via"])
        )
    for name in cast(list[str], sk.get("missing_preferred", []))[:2]:
        check.append(
            _point(f"{name} is a nice-to-have they don't list.", "posting", f"Nice to have: {name}")
        )

    wanted = [t.lower() for t in c.desired_titles]
    if any(w and (w in j.title.lower() or j.title.lower() in w) for w in wanted):
        appeal.append(
            _point("The title is one they say they want.", "profile", c.desired_titles[0])
        )
    if c.work_modes and j.work_mode in c.work_modes:
        appeal.append(_point(f"It's {j.work_mode}, which they asked for."))
    loc = comps["location"]
    if float(cast(float, loc["score"])) >= 0.75 and j.work_mode != "remote":
        appeal.append(_point(str(loc["reason"]) + "."))
    for d in cast(list[dict[str, str]], comps["preferences"].get("details", [])):
        if d["fit"] == "match" and d["name"] == "salary":
            appeal.append(_point("The pay meets the minimum they set."))
        elif d["fit"] == "match" and d["name"] == "industry":
            appeal.append(_point(d["reason"] + "."))
        elif d["fit"] == "mismatch":
            check.append(_point(d["reason"] + "."))
    return {"fits": fits[:5], "check": check[:5], "appeal": appeal[:4]}


def gate_reason(code: str | None, c: CandidateFeatures, j: JobFeatures) -> str | None:
    """The broken rule in words, for the 'set aside' list."""
    if code == "dealbreaker:work_mode":
        return f"The role is {j.work_mode}; you only want {' or '.join(c.work_modes)}."
    if code == "dealbreaker:salary" and j.salary_max is not None and c.min_salary is not None:
        return (
            f"Pays up to {_money(j.salary_max, j.salary_currency)}; "
            f"your minimum is {_money(c.min_salary, c.salary_currency)}."
        )
    if code == "dealbreaker:employment_type":
        wanted = " or ".join(t.replace("_", " ") for t in c.employment_types)
        return f"It's {j.employment_type.replace('_', ' ')}; you only want {wanted}."
    if code == "dealbreaker:industry":
        return f"It's in {j.company_industry}, an industry you ruled out."
    if code == "dealbreaker:location":
        places = ", ".join(c.preferred_countries)
        return f"It's based in {j.country}; you only want {places} and won't relocate."
    return {
        "company_blocked": "You blocked this company.",
        "dismissed": "You marked this job not interested.",
        "job_not_published": "The job is no longer open.",
    }.get(code or "")


def explain(
    comps: dict[str, dict[str, object]], direction: Direction
) -> tuple[list[str], list[str]]:
    """Plain-language reasons derived only from the component data (always faithful)."""
    highlights: list[str] = []
    gaps: list[str] = []
    sk = comps["skills"]
    matched = cast(list[str], sk.get("matched", []))
    req_total = int(cast(int, sk.get("required_total", 0)) or 0)
    missing_req = cast(list[str], sk.get("missing_required", []))
    if req_total:
        have = req_total - len(missing_req)
        highlights.append(f"Has {have} of {req_total} required skills")
    if matched:
        highlights.append("Matching skills: " + ", ".join(matched[:5]))
    for p in sk.get("partial", []):  # type: ignore[attr-defined]
        gaps.append(f"{p['skill']} (partial: {p['via']})")
    gaps += [f"{s} (required)" for s in missing_req]
    gaps += [f"{s} (nice to have)" for s in sk.get("missing_preferred", [])]  # type: ignore[attr-defined]
    ex = comps["experience"]
    if ex["required_min"] is not None or ex["required_max"] is not None:
        rng = (
            f"{ex['required_min']:g}–{ex['required_max']:g}"
            if ex["required_min"] is not None and ex["required_max"] is not None
            else f"{(ex['required_min'] or 0):g}+"
        )
        line = f"{float(ex['candidate_years']):g} years of experience (role asks for {rng})"  # type: ignore[arg-type]
        (highlights if float(ex["score"]) >= 0.8 else gaps).append(line)  # type: ignore[arg-type]
    loc = comps["location"]
    if float(loc["score"]) >= 0.75:  # type: ignore[arg-type]
        highlights.append(str(loc["reason"]))
    elif float(loc["score"]) <= 0.4:  # type: ignore[arg-type]
        gaps.append(str(loc["reason"]))
    for d in comps["preferences"].get("details", []):  # type: ignore[attr-defined]
        if d["fit"] == "match" and d["name"] != "employment_type":
            highlights.append(d["reason"])
        elif d["fit"] == "mismatch":
            gaps.append(d["reason"])
    role = comps["role"]
    if float(role["score"]) >= 0.7:  # type: ignore[arg-type]
        highlights.append(
            "Strong title fit" if direction == "candidate_to_job" else "Relevant past roles"
        )
    return highlights[:6], gaps[:8]


def with_extra_skill(c: CandidateFeatures, skill: SkillRef) -> CandidateFeatures:
    """Counterfactual candidate for skill-gap analysis."""
    skills = dict(c.skills)
    skills[skill.id] = (skill, None)
    return replace(c, skills=skills)
