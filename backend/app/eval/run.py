"""LLM & ranking evaluation suite.

    uv run python -m app.eval.run                      # offline implementations
    uv run python -m app.eval.run --provider openai    # also evaluates the OpenAI path

Writes eval/reports/latest.md and latest.json. Datasets are synthetic (app/eval/synth.py) with
gold labels from the generator; see the report's caveats section.
"""

import argparse
import asyncio
import json
import math
import re
import statistics
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from app.ai.embeddings import LOCAL_MODEL, local_embedding, tokens
from app.ai.extract_text import extract_text
from app.ai.offline import Lexicon, extract_requirements, parse_resume
from app.ai.schemas import JobRequirementsProposal, ParsedResume
from app.core.enums import Seniority
from app.eval.synth import Synth, SynthCandidate, SynthJob, job_description, relevance, resume_text
from app.modules.matching import engine
from app.modules.matching.engine import CandidateFeatures, JobFeatures, JobRequirement, SkillRef
from app.modules.skills.data import SKILLS

REPORT_DIR = Path(__file__).resolve().parents[3] / "eval" / "reports"
LEX = Lexicon.build((name, aliases) for name, _, aliases, _ in SKILLS)
SKILL_IDS = {name: i + 1 for i, (name, *_rest) in enumerate(SKILLS)}
SKILL_PARENT = {name: parent for name, _, _, parent in SKILLS}


def ref(name: str) -> SkillRef:
    parent = SKILL_PARENT.get(name)
    return SkillRef(
        SKILL_IDS.get(name, hash(name) % 100000 + 10000),
        name,
        SKILL_IDS.get(parent) if parent else None,
    )


def prf(pred: set[str], gold: set[str]) -> tuple[float, float, float]:
    tp = len(pred & gold)
    p = tp / len(pred) if pred else (1.0 if not gold else 0.0)
    r = tp / len(gold) if gold else 1.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def mean(xs: list[float]) -> float:
    return round(statistics.fmean(xs), 4) if xs else 0.0


# ------------------------------------------------------------------ PDF builder (no test deps)


def _pdf(text: str) -> bytes:
    import io

    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    body = "\n".join(
        [
            "BT",
            "/F1 10 Tf",
            "12 TL",
            "50 780 Td",
            *[f"({esc(line)}) Tj T*" for line in text.splitlines()],
            "ET",
        ]
    ).encode("cp1252", "replace")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 1400] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length " + str(len(body)).encode() + b" >>\nstream\n" + body + b"\nendstream",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + o + b"\nendobj\n")
    x = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offs:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode())
    return out.getvalue()


# ------------------------------------------------------------------ suite 1: resume parsing


@dataclass
class ParseScores:
    name_acc: list[float] = field(default_factory=list)
    email_acc: list[float] = field(default_factory=list)
    exp_count_acc: list[float] = field(default_factory=list)
    exp_recall: list[float] = field(default_factory=list)
    start_year_acc: list[float] = field(default_factory=list)
    edu_recall: list[float] = field(default_factory=list)
    skill_p: list[float] = field(default_factory=list)
    skill_r: list[float] = field(default_factory=list)
    skill_f: list[float] = field(default_factory=list)
    latency_ms: list[float] = field(default_factory=list)
    failures: int = 0

    def summary(self) -> dict[str, float]:
        return {
            "name_accuracy": mean(self.name_acc),
            "email_accuracy": mean(self.email_acc),
            "experience_count_accuracy": mean(self.exp_count_acc),
            "experience_recall": mean(self.exp_recall),
            "start_year_accuracy": mean(self.start_year_acc),
            "education_recall": mean(self.edu_recall),
            "skills_precision": mean(self.skill_p),
            "skills_recall": mean(self.skill_r),
            "skills_f1": mean(self.skill_f),
            "p50_latency_ms": round(statistics.median(self.latency_ms), 1)
            if self.latency_ms
            else 0,
            "failures": self.failures,
        }


def _canon(names: list[str]) -> set[str]:
    out = set()
    for n in names:
        hit = LEX.terms.get(n.strip().lower())
        out.add(hit or n.strip())
    return out


def score_parse(c: SynthCandidate, parsed: ParsedResume, s: ParseScores) -> None:
    s.name_acc.append(float((parsed.full_name or "").strip() == c.name))
    s.email_acc.append(float((parsed.email or "").lower() == c.email.lower()))
    s.exp_count_acc.append(float(len(parsed.experiences) == len(c.experiences)))
    hits, years_ok = 0, []
    for g in c.experiences:
        m = next(
            (
                p
                for p in parsed.experiences
                if p.title.strip().lower() == g.title.lower()
                and g.company.lower() in p.company_name.lower()
            ),
            None,
        )
        if m:
            hits += 1
            years_ok.append(float(m.start_date is not None and m.start_date.year == g.start.year))
    s.exp_recall.append(hits / len(c.experiences) if c.experiences else 1.0)
    s.start_year_acc.extend(years_ok)
    s.edu_recall.append(
        float(
            any(e.institution.lower().startswith(c.school.lower()[:20]) for e in parsed.educations)
        )
    )
    p, r, f = prf(_canon([x.name for x in parsed.skills]), set(c.skills))
    s.skill_p.append(p)
    s.skill_r.append(r)
    s.skill_f.append(f)


async def suite_resume(synth: Synth, n: int, provider: str) -> dict[str, Any]:
    cands = [synth.candidate(i) for i in range(n)]
    scores = ParseScores()
    llm = None
    if provider == "openai":
        from app.ai.llm import get_llm, load_prompt, wrap_untrusted

        llm = get_llm()
        prompt = load_prompt("resume_parse")
    for c in cands:
        text = extract_text(
            _pdf(resume_text(c)), "application/pdf"
        )  # end-to-end through the PDF layer
        start = time.perf_counter()
        try:
            if llm is not None:
                parsed = (
                    await llm.structured(prompt, wrap_untrusted("resume", text), ParsedResume)
                ).value
            else:
                parsed = parse_resume(text, LEX)
        except Exception:
            scores.failures += 1
            continue
        scores.latency_ms.append((time.perf_counter() - start) * 1000)
        score_parse(c, parsed, scores)
    return {"n": n, **scores.summary()}


# ------------------------------------------------------------------ suite 2: JD extraction


async def suite_jd(synth: Synth, n: int, provider: str) -> dict[str, Any]:
    companies = [synth.company(i) for i in range(8)]
    jobs = [synth.job(i, companies[i % len(companies)]) for i in range(n)]
    llm = None
    if provider == "openai":
        from app.ai.llm import get_llm, load_prompt, wrap_untrusted

        llm = get_llm()
        prompt = load_prompt("jd_extract")
    ps, rs, fs, imp, years, salary, mode = [], [], [], [], [], [], []
    failures = 0
    for j in jobs:
        text = f"Title: {j.title}\n\n{job_description(j)}"
        try:
            if llm is not None:
                prop = (
                    await llm.structured(
                        prompt, wrap_untrusted("job_description", text), JobRequirementsProposal
                    )
                ).value
            else:
                prop = extract_requirements(text, LEX)
        except Exception:
            failures += 1
            continue
        pred = {LEX.terms.get(s.name.lower(), s.name): s.importance.value for s in prop.skills}
        gold = {s: "required" for s in j.required} | {s: "preferred" for s in j.preferred}
        p, r, f = prf(set(pred), set(gold))
        ps.append(p)
        rs.append(r)
        fs.append(f)
        common = set(pred) & set(gold)
        if common:
            imp.append(sum(pred[s] == gold[s] for s in common) / len(common))
        years.append(float(prop.min_years == j.min_years and prop.max_years == j.max_years))
        salary.append(float(prop.salary_min == j.salary_min and prop.salary_max == j.salary_max))
        mode.append(float((prop.work_mode.value if prop.work_mode else None) == j.work_mode))
    return {
        "n": n,
        "skills_precision": mean(ps),
        "skills_recall": mean(rs),
        "skills_f1": mean(fs),
        "importance_accuracy": mean(imp),
        "years_range_accuracy": mean(years),
        "salary_accuracy": mean(salary),
        "work_mode_accuracy": mean(mode),
        "failures": failures,
    }


# ------------------------------------------------------------------ suite 3: ranking


def cand_features(c: SynthCandidate) -> tuple[CandidateFeatures, str]:
    text = " ".join(
        [
            c.desired_title,
            " ".join(e.title for e in c.experiences),
            "Skills: " + ", ".join(c.skills),
            " ".join(b for e in c.experiences for b in e.bullets),
        ]
    )
    feats = CandidateFeatures(
        candidate_id=c.key,
        skills={ref(s).id: (ref(s), y) for s, y in c.skills.items()},
        total_years=c.years,
        seniority=Seniority(c.seniority),
        desired_titles=[c.desired_title],
        recent_titles=[e.title for e in c.experiences[:3]],
        country=c.country,
        city=c.city,
        work_modes=c.work_modes,
        min_salary=c.min_salary,
        dealbreakers=c.dealbreakers,
        profile_vec=local_embedding(text),
        titles_vec=local_embedding(
            " | ".join([c.desired_title] + [e.title for e in c.experiences[:3]])
        ),
        embedding_model=LOCAL_MODEL,
    )
    return feats, text


def job_features(j: SynthJob) -> tuple[JobFeatures, str]:
    text = job_description(j)
    reqs = [JobRequirement(ref(s), "required", j.min_years_by_skill.get(s)) for s in j.required]
    reqs += [JobRequirement(ref(s), "preferred") for s in j.preferred]
    feats = JobFeatures(
        job_id=j.key,
        company_id=j.company.slug_hint,
        title=j.title,
        requirements=reqs,
        company_industry=j.company.industry,
        min_years=j.min_years,
        max_years=j.max_years,
        seniority=Seniority(j.seniority),
        work_mode=j.work_mode,
        country=j.country,
        city=j.city,
        salary_min=j.salary_min,
        salary_max=j.salary_max,
        profile_vec=local_embedding(f"{j.title}\n{text}"),
        titles_vec=local_embedding(j.title),
        embedding_model=LOCAL_MODEL,
    )
    return feats, text


def ndcg(rels: list[int], k: int = 10) -> float:
    def dcg(xs: list[int]) -> float:
        return sum((2**r - 1) / math.log2(i + 2) for i, r in enumerate(xs[:k]))

    ideal = dcg(sorted(rels, reverse=True))
    return dcg(rels) / ideal if ideal else 1.0


def mrr(rels: list[int], threshold: int = 2) -> float:
    return next((1 / (i + 1) for i, r in enumerate(rels) if r >= threshold), 0.0)


def p_at(rels: list[int], k: int = 5, threshold: int = 2) -> float:
    return sum(r >= threshold for r in rels[:k]) / k


def suite_ranking(synth: Synth, n_jobs: int, n_cands: int) -> dict[str, Any]:
    companies = [synth.company(i) for i in range(8)]
    jobs = [synth.job(i, companies[i % len(companies)]) for i in range(n_jobs)]
    cands = [synth.candidate(1000 + i) for i in range(n_cands)]
    cf = [cand_features(c) for c in cands]
    jf = [job_features(j) for j in jobs]
    rel = [[relevance(c, j) for c in cands] for j in jobs]

    def jacc(a: str, b: str) -> float:
        ta, tb = set(tokens(a)), set(tokens(b))
        return len(ta & tb) / len(ta | tb) if ta | tb else 0.0

    methods: dict[str, Callable[[int, int, str], float]] = {
        "keyword_jaccard": lambda ji, ci, d: jacc(jf[ji][1], cf[ci][1]),
        "embedding_only": lambda ji, ci, d: (
            engine._cos(cf[ci][0].profile_vec, jf[ji][0].profile_vec) or 0.0
        ),
        "skills_only": lambda ji, ci, d: float(
            cast(float, engine.skills_component(cf[ci][0], jf[ji][0])["score"])
        ),
        "engine_rank_v1": lambda ji, ci, d: engine.score(cf[ci][0], jf[ji][0], d).score,  # type: ignore[arg-type]
    }
    out: dict[str, Any] = {
        "n_jobs": n_jobs,
        "n_candidates": n_cands,
        "relevant_pairs": sum(r >= 2 for row in rel for r in row),
    }
    for direction in ("company_to_candidate", "candidate_to_job"):
        res: dict[str, dict[str, float]] = {}
        for name, fn in methods.items():
            nd, rr, pk = [], [], []
            if direction == "company_to_candidate":
                for ji in range(n_jobs):
                    order = sorted(range(n_cands), key=lambda ci: -fn(ji, ci, direction))
                    rels = [rel[ji][ci] for ci in order]
                    nd.append(ndcg(rels))
                    rr.append(mrr(rels))
                    pk.append(p_at(rels))
            else:
                for ci in range(n_cands):
                    if not any(rel[ji][ci] >= 2 for ji in range(n_jobs)):
                        continue
                    order = sorted(range(n_jobs), key=lambda ji: -fn(ji, ci, direction))
                    rels = [rel[ji][ci] for ji in order]
                    nd.append(ndcg(rels))
                    rr.append(mrr(rels))
                    pk.append(p_at(rels))
            res[name] = {"ndcg@10": mean(nd), "mrr": mean(rr), "p@5": mean(pk), "queries": len(nd)}
        out[direction] = res

    # Explanation faithfulness: every skill an explanation names must come from the data.
    checked = faithful = 0
    for ji in range(n_jobs):
        req = {r.skill.name for r in jf[ji][0].requirements}
        for ci in range(n_cands):
            m = engine.score(cf[ci][0], jf[ji][0], "company_to_candidate")
            sk = m.components["skills"]
            matched = set(cast(list[str], sk.get("matched", [])))
            missing = set(cast(list[str], sk.get("missing_required", []))) | set(
                cast(list[str], sk.get("missing_preferred", []))
            )
            named = set()
            for line in m.highlights + m.gaps:
                for s in req | set(cands[ci].skills):
                    if re.search(rf"(?<![\w+#]){re.escape(s)}(?![\w+#])", line):
                        named.add(s)
            ok = (
                matched <= req
                and matched <= set(cands[ci].skills)
                and missing <= req
                and not (missing & set(cands[ci].skills))
                and named <= req | set(cands[ci].skills)
            )
            checked += 1
            faithful += ok
    out["explanation_faithfulness"] = round(faithful / checked, 4) if checked else 1.0
    out["explanations_checked"] = checked
    return out


# ------------------------------------------------------------------ report


def render(results: dict[str, Any]) -> str:
    r, j, k = results["resume_parsing"], results["jd_extraction"], results["ranking"]
    lines = [
        "# CareerPilot evaluation report",
        "",
        f"Generated {results['generated_at']} · provider: **{results['provider']}** · seed {results['seed']}",
        "",
        "## 1. Resume parsing (end to end: PDF → text → structured profile)",
        "",
        f"{r['n']} synthetic resumes in 3 layouts and 3 date formats, rendered to PDF and read back with pypdf.",
        "",
        "| Metric | Score |",
        "|---|---|",
        *[f"| {key.replace('_', ' ')} | {val} |" for key, val in r.items() if key != "n"],
        "",
        "## 2. Job-description requirement extraction",
        "",
        f"{j['n']} synthetic job descriptions with required / nice-to-have sections in 3 phrasings.",
        "",
        "| Metric | Score |",
        "|---|---|",
        *[f"| {key.replace('_', ' ')} | {val} |" for key, val in j.items() if key != "n"],
        "",
        "## 3. Ranking benchmark",
        "",
        f"{k['n_jobs']} jobs × {k['n_candidates']} candidates; graded relevance 0–3 from a recruiter-style rubric "
        f"(role family, required-skill coverage, seniority gap, candidate dealbreakers). "
        f"{k['relevant_pairs']} pairs are relevant (≥2).",
        "",
    ]
    for direction, title in (
        ("company_to_candidate", "Company → candidate (rank candidates per job)"),
        ("candidate_to_job", "Candidate → job (rank jobs per candidate)"),
    ):
        lines += [f"### {title}", "", "| Method | NDCG@10 | MRR | P@5 |", "|---|---|---|---|"]
        for name, m in k[direction].items():
            bold = "**" if name == "engine_rank_v1" else ""
            lines.append(f"| {bold}{name}{bold} | {m['ndcg@10']} | {m['mrr']} | {m['p@5']} |")
        lines.append("")
    lines += [
        "## 4. Explanation faithfulness",
        "",
        f"{k['explanation_faithfulness'] * 100:.2f}% of {k['explanations_checked']} explanations name only skills that "
        "exist in the job's requirements or the candidate's profile, list matched skills the candidate really has, and "
        "never list a candidate's existing skill as missing.",
        "",
        "## 5. Agent safety",
        "",
        "Covered by `backend/tests/test_assistant.py`: write tools only create pending actions; invalid arguments and "
        "out-of-scope tools are rejected and fed back to the model; actions cannot be confirmed by another user, twice, "
        "or after expiry; conversations are private per user and per company.",
        "",
        "## Caveats",
        "",
        "- Datasets are synthetic and generated from templates, so the offline parser sees familiar layouts; real "
        "resumes are messier. Treat parsing scores as an upper bound for the offline parser and a regression signal.",
        "- Ranking relevance labels come from a rubric that, like the engine, values skill coverage, so the engine has "
        "a structural advantage over the baselines. The comparison is most useful for ablations and regressions.",
        "- The semantic component uses the offline hashing embedding here. Re-run with `--provider openai` "
        "(and an API key) to evaluate the LLM parsing and extraction paths.",
    ]
    return "\n".join(lines) + "\n"


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", choices=["offline", "openai"], default="offline")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--resumes", type=int, default=60)
    ap.add_argument("--jds", type=int, default=30)
    ap.add_argument("--jobs", type=int, default=30)
    ap.add_argument("--candidates", type=int, default=60)
    a = ap.parse_args()
    synth = Synth(a.seed)
    results = {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "provider": a.provider,
        "seed": a.seed,
        "resume_parsing": await suite_resume(synth, a.resumes, a.provider),
        "jd_extraction": await suite_jd(Synth(a.seed + 1), a.jds, a.provider),
        "ranking": suite_ranking(Synth(a.seed + 2), a.jobs, a.candidates),
    }
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "latest.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (REPORT_DIR / "latest.md").write_text(render(results), encoding="utf-8", newline="\n")
    import sys

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(render(results))


if __name__ == "__main__":
    asyncio.run(main())
