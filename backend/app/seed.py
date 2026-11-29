"""Demo data: `python -m app.cli seed-demo`.

Drives the real API in-process, so seeded data passes exactly the same validation, row-level
security, matching and embedding pipeline as real usage. Idempotent: does nothing if the demo
admin already exists. All people and companies are synthetic.
"""

import asyncio
import logging
import random
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from app.core.config import settings
from app.core.email import ConsoleEmailSender
from app.core.rate_limit import NoopRateLimiter
from app.core.tasks import EagerTaskQueue
from app.eval.run import _pdf
from app.eval.synth import Synth, SynthCandidate, job_description, resume_text

log = logging.getLogger("seed")
DEMO_PASSWORD = "CareerPilot-demo-2026"  # noqa: S105 - published demo credential
DEMO = {
    "candidate": "candidate@demo.careerpilot.dev",
    "admin": "admin@demo.careerpilot.dev",
    "recruiter": "recruiter@demo.careerpilot.dev",
}
API = settings.api_prefix


async def _csrf(request: httpx.Request) -> None:
    jar = request.headers.get("cookie", "")
    for part in jar.split("; "):
        if part.startswith("cp_csrf="):
            request.headers["X-CSRF-Token"] = part[8:]


class Client:
    def __init__(self, app: Any) -> None:
        self.c = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            # Secure cookies (CP_COOKIE_SECURE=true in prod) are only sent back over https.
            base_url="https://seed" if settings.cookie_secure else "http://seed",
            event_hooks={"request": [_csrf]},
            timeout=60,
        )

    async def call(self, method: str, path: str, **kw: Any) -> Any:
        r = await self.c.request(method, f"{API}{path}", **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {path} -> {r.status_code}: {r.text[:300]}")
        return (
            r.json()
            if r.content and r.headers.get("content-type", "").startswith("application/json")
            else None
        )

    async def register(self, email: str, name: str, kind: str) -> Any:
        return await self.call(
            "POST",
            "/auth/register",
            json={
                "email": email,
                "password": DEMO_PASSWORD,
                "full_name": name,
                "account_type": kind,
                "accept_terms_version": settings.terms_version,
            },
        )

    async def close(self) -> None:
        await self.c.aclose()


async def _candidate(app: Any, c: SynthCandidate, email: str, with_resume: bool) -> Client:
    cl = Client(app)
    await cl.register(email, c.name, "candidate")
    await cl.call(
        "POST", "/candidates/me/consents", json={"consent_type": "ai_processing", "granted": True}
    )
    if with_resume:
        r = await cl.call(
            "POST",
            "/candidates/me/resumes",
            files={
                "file": (
                    f"{c.name.split()[0].lower()}-resume.pdf",
                    _pdf(resume_text(c)),
                    "application/pdf",
                )
            },
        )
        await cl.call("POST", f"/candidates/me/resumes/{r['id']}/apply", json={})
    else:
        for e in c.experiences:
            await cl.call(
                "POST",
                "/candidates/me/experiences",
                json={
                    "title": e.title,
                    "company_name": e.company,
                    "company_industry": e.industry,
                    "start_date": e.start.isoformat(),
                    "end_date": e.end.isoformat() if e.end else None,
                    "is_current": e.end is None,
                    "description": "\n".join(e.bullets),
                },
            )
        await cl.call(
            "PUT",
            "/candidates/me/skills",
            json=[{"name": s, "years": y} for s, y in c.skills.items()],
        )
    await cl.call(
        "PATCH",
        "/candidates/me/profile",
        json={
            "headline": f"{c.desired_title} · {c.years:g} years",
            "location_city": c.city,
            "location_country": c.country,
            "seniority": c.seniority,
            "summary": f"{c.desired_title} focused on {', '.join(list(c.skills)[:3])}.",
        },
    )
    await cl.call(
        "PUT",
        "/candidates/me/preferences",
        json={
            "desired_titles": [c.desired_title],
            "work_modes": c.work_modes,
            "min_salary": c.min_salary,
            "salary_currency": "USD",
            "employment_types": ["full_time"],
            "dealbreakers": c.dealbreakers,
        },
    )
    if c.discoverable:
        await cl.call(
            "PUT",
            "/candidates/me/privacy",
            json={
                "visibility": "discoverable",
                "job_search_status": random.choice(["active", "open"]),
                "discoverability_consent": True,
            },
        )
    return cl


async def seed() -> None:
    from app.main import create_app

    app = create_app(settings)
    app.state.tasks = EagerTaskQueue()
    app.state.rate_limiter = NoopRateLimiter()
    app.state.email = ConsoleEmailSender()

    probe = Client(app)
    r = await probe.c.post(
        f"{API}/auth/login", json={"email": DEMO["admin"], "password": DEMO_PASSWORD}
    )
    await probe.close()
    if r.status_code == 200:
        print("seed-demo: demo data already present")
        return

    random.seed(42)
    synth = Synth(2026)
    clients: list[Client] = []

    # --- companies, members, jobs
    companies, jobs = [], []
    for ci in range(3):
        sc = synth.company(ci)
        admin = Client(app)
        clients.append(admin)
        admin_email = DEMO["admin"] if ci == 0 else f"admin{ci}@demo.careerpilot.dev"
        await admin.register(
            admin_email, ["Morgan Lee", "Dana Brooks", "Kai Moreno"][ci], "company_member"
        )
        company = await admin.call(
            "POST",
            "/companies",
            json={
                "name": sc.name,
                "industry": sc.industry,
                "size_range": sc.size,
                "hq_city": sc.city,
                "hq_country": sc.country,
                "website": f"https://{sc.slug_hint}.example.com",
                "description": f"{sc.name} builds {sc.industry.lower()} products used by millions. "
                "We value ownership, kindness and shipping often.",
            },
        )
        recruiter = Client(app)
        clients.append(recruiter)
        rec_email = DEMO["recruiter"] if ci == 0 else f"recruiter{ci}@demo.careerpilot.dev"
        await recruiter.register(
            rec_email, ["Riley Chen", "Sam Patel", "Ari Novak"][ci], "company_member"
        )
        inv = await admin.call(
            "POST", "/company/invitations", json={"email": rec_email, "role": "recruiter"}
        )
        token = await _invite_token(inv["id"])
        await recruiter.call("POST", f"/invitations/{token}/accept")
        families = ["backend", "data", "frontend", "devops", "ml"] if ci == 0 else None
        for ji in range(5 if ci == 0 else 4):
            sj = synth.job(ci * 10 + ji, sc, families[ji] if families else None)
            job = await recruiter.call(
                "POST",
                "/company/jobs",
                json={
                    "title": sj.title,
                    "description_md": job_description(sj),
                    "work_mode": sj.work_mode,
                    "location_city": sj.city,
                    "location_country": sj.country,
                    "seniority": sj.seniority,
                    "min_years": sj.min_years,
                    "max_years": sj.max_years,
                    "salary_min": sj.salary_min,
                    "salary_max": sj.salary_max,
                    "employment_type": "full_time",
                },
            )
            await recruiter.call(
                "PUT",
                f"/company/jobs/{job['id']}/requirements",
                json={
                    "skills": [
                        *[
                            {"name": s, "min_years": sj.min_years_by_skill.get(s)}
                            for s in sj.required
                        ],
                        *[{"name": s, "importance": "preferred"} for s in sj.preferred],
                    ]
                },
            )
            if ji < (4 if ci == 0 else 3):
                await recruiter.call("POST", f"/company/jobs/{job['id']}/publish")
                jobs.append((ci, job, recruiter))
        companies.append((company, admin, recruiter))

    # --- candidates
    demo_c = synth.candidate(0, "backend")
    demo_c.name, demo_c.discoverable, demo_c.work_modes, demo_c.dealbreakers = (
        "Jordan Rivera",
        True,
        ["remote", "hybrid"],
        [],
    )
    demo = await _candidate(app, demo_c, DEMO["candidate"], with_resume=True)
    clients.append(demo)
    others = []
    for i in range(1, 24):
        sc_ = synth.candidate(i)
        cl = await _candidate(
            app,
            sc_,
            f"{sc_.name.lower().replace(' ', '.')}.{i}@demo.careerpilot.dev",
            with_resume=i % 4 == 0,
        )
        clients.append(cl)
        others.append((sc_, cl))

    # --- applications and pipeline activity
    now = datetime.now(UTC)
    first_jobs = [j for ci, j, _ in jobs if ci == 0]
    demo_apps = []
    for job in first_jobs[:2]:
        demo_apps.append(
            await demo.call(
                "POST",
                "/applications",
                json={"job_id": job["id"], "cover_letter": "I'd love to help scale your platform."},
            )
        )
    _, _, rec0 = companies[0]
    await rec0.call(
        "POST",
        f"/company/applications/{demo_apps[0]['id']}/transition",
        json={"to_stage": "shortlisted"},
    )
    await rec0.call(
        "POST",
        f"/company/applications/{demo_apps[0]['id']}/interviews",
        json={
            "kind": "technical",
            "scheduled_at": (now + timedelta(days=3)).isoformat(),
            "location_or_link": "https://meet.example.com/careerpilot-demo",
        },
    )
    await rec0.call(
        "POST",
        f"/company/applications/{demo_apps[0]['id']}/notes",
        json={"body": "Strong API design background; check Kubernetes depth in the interview."},
    )

    stages = ["screening", "shortlisted", "rejected", "interviewing", "offer", "hired"]
    for idx, (_, cl) in enumerate(others[:16]):
        ci, job, rec = jobs[idx % len(jobs)]
        try:
            app_ = await cl.call("POST", "/applications", json={"job_id": job["id"]})
        except RuntimeError:
            continue
        target = stages[idx % len(stages)]
        path = {
            "screening": ["screening"],
            "shortlisted": ["screening", "shortlisted"],
            "rejected": ["rejected"],
            "interviewing": ["shortlisted", "interviewing"],
            "offer": ["shortlisted", "interviewing", "offer"],
            "hired": ["shortlisted", "interviewing", "offer", "hired"],
        }[target]
        for step in path:
            body: dict[str, Any] = {"to_stage": step}
            if step == "rejected":
                body["reason_code"] = random.choice(["skills", "experience", "location"])
            await rec.call("POST", f"/company/applications/{app_['id']}/transition", json=body)

    # A recruiter at the second company reaches out to the demo candidate.
    demo_id = (await demo.call("GET", "/auth/me"))["candidate"]["id"]
    _, _, rec1 = companies[1]
    await rec1.call(
        "POST",
        f"/company/candidates/{demo_id}/contact-requests",
        json={
            "message": "Hi Jordan, your backend platform experience is a great fit for our team. Open to a chat?"
        },
    )

    await _verify_demo_emails()
    for cl in clients:
        await cl.close()
    print(f"seed-demo: done. Demo logins (password: {DEMO_PASSWORD})")
    for role, email in DEMO.items():
        print(f"  {role:10s} {email}")


async def _invite_token(invitation_id: str) -> str:
    """Seeding only: mint a fresh token for a seeded invitation (emails are not delivered)."""
    from app.core.security import generate_token, hash_token

    token = generate_token()
    _owner_sql(
        "UPDATE company_invitations SET token_hash = %s WHERE id = %s",
        (hash_token(token), invitation_id),
    )
    return token


async def _verify_demo_emails() -> None:
    _owner_sql(
        "UPDATE users SET email_verified_at = now() WHERE email LIKE %s",
        ("%@demo.careerpilot.dev",),
    )


def _owner_sql(sql: str, params: tuple[Any, ...] = ()) -> None:
    """Owner connection for the few seeding steps that sit outside the product API.
    Synchronous psycopg: its async mode cannot use Windows' default event loop."""
    import psycopg

    dsn = settings.migration_database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute(sql, params)  # type: ignore[arg-type]


def reset() -> None:
    """Remove every demo account and the companies they belong to (cascades clean the rest)."""
    _owner_sql(
        "DELETE FROM companies WHERE id IN (SELECT m.company_id FROM company_members m "
        "JOIN users u ON u.id = m.user_id WHERE u.email LIKE %s)",
        ("%@demo.careerpilot.dev",),
    )
    _owner_sql("DELETE FROM users WHERE email LIKE %s", ("%@demo.careerpilot.dev",))


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING)
    if argv and "--reset" in argv:
        reset()
        print("seed-demo: removed existing demo data")
    asyncio.run(seed())
    return 0
