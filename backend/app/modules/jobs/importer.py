"""One-time import of real job openings from companies' public careers pages.

Source: Greenhouse's public Job Board API (``boards-api.greenhouse.io``), which companies use
to publish their openings for display elsewhere. Every imported job keeps a link back to the
company's own posting (``source_url``), candidates apply there, and the UI names the source.

Run once with ``python -m app.cli import-jobs --limit N``. After a successful import the
command refuses to run again unless ``--force`` is passed: the feature is off by default.
No AI is used: requirements come from the offline extractor and embeddings are local.
"""

import html
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any

import httpx
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.ai.offline import Lexicon, extract_requirements
from app.core.config import get_settings
from app.core.enums import EmploymentType, JobStatus, Seniority, SkillImportance, WorkMode
from app.modules.companies.models import Company
from app.modules.jobs.models import Job, JobSkill
from app.modules.skills.models import Skill

SOURCE = "greenhouse"
API = "https://boards-api.greenhouse.io/v1/boards"
# Companies that publish their openings through Greenhouse's public board API.
BOARDS = [
    "stripe",
    "databricks",
    "airbnb",
    "gitlab",
    "figma",
    "coinbase",
    "cloudflare",
    "reddit",
    "robinhood",
    "twilio",
    "asana",
    "instacart",
    "dropbox",
    "duolingo",
    "discord",
]
TECH = re.compile(
    r"\b(engineer|engineering|developer|software|data|machine learning|ml|ai|scientist|"
    r"sre|devops|security|infrastructure|platform|backend|frontend|full[- ]?stack|mobile|"
    r"ios|android|designer|product manager|analyst)\b",
    re.I,
)

COUNTRIES = {
    "india": "IN",
    "united states": "US",
    "usa": "US",
    "us": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "england": "GB",
    "canada": "CA",
    "germany": "DE",
    "ireland": "IE",
    "netherlands": "NL",
    "singapore": "SG",
    "australia": "AU",
    "france": "FR",
    "spain": "ES",
    "japan": "JP",
    "brazil": "BR",
    "mexico": "MX",
    "poland": "PL",
    "portugal": "PT",
    "sweden": "SE",
    "switzerland": "CH",
    "israel": "IL",
    "south korea": "KR",
    "korea": "KR",
    "italy": "IT",
    "denmark": "DK",
    "argentina": "AR",
    "colombia": "CO",
    "philippines": "PH",
}
US_STATES = {
    "AL",
    "AK",
    "AZ",
    "AR",
    "CA",
    "CO",
    "CT",
    "DE",
    "FL",
    "GA",
    "HI",
    "ID",
    "IL",
    "IN",
    "IA",
    "KS",
    "KY",
    "LA",
    "ME",
    "MD",
    "MA",
    "MI",
    "MN",
    "MS",
    "MO",
    "MT",
    "NE",
    "NV",
    "NH",
    "NJ",
    "NM",
    "NY",
    "NC",
    "ND",
    "OH",
    "OK",
    "OR",
    "PA",
    "RI",
    "SC",
    "SD",
    "TN",
    "TX",
    "UT",
    "VT",
    "VA",
    "WA",
    "WV",
    "WI",
    "WY",
    "DC",
}


class _Markdown(HTMLParser):
    """Small HTML-to-Markdown converter for job descriptions: headings, lists, paragraphs."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("h1", "h2", "h3", "h4"):
            self.out.append("\n\n## ")
        elif tag == "li":
            self.out.append("\n- ")
        elif tag in ("p", "div", "br", "ul", "ol"):
            self.out.append("\n\n" if tag != "br" else "\n")
        elif tag in ("strong", "b"):
            self.out.append("**")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("strong", "b"):
            self.out.append("**")
        elif tag in ("h1", "h2", "h3", "h4", "p"):
            self.out.append("\n")

    def handle_data(self, data: str) -> None:
        self.out.append(re.sub(r"\s+", " ", data))


def to_markdown(raw_html: str, limit: int = 8000) -> str:
    parser = _Markdown()
    parser.feed(html.unescape(raw_html or ""))
    text = "".join(parser.out)
    text = re.sub(r"\*\*\s*\*\*", "", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:limit]


def parse_location(name: str) -> tuple[WorkMode, str | None, str | None]:
    low = (name or "").lower()
    mode = (
        WorkMode.remote
        if "remote" in low
        else WorkMode.hybrid
        if "hybrid" in low
        else WorkMode.onsite
    )
    parts = [p.strip() for p in re.split(r"[,;|/\-\u2013]", name or "") if p.strip()]
    country = None
    for p in reversed(parts):
        key = p.lower()
        if key in COUNTRIES:
            country = COUNTRIES[key]
            break
        if p.upper() in US_STATES and len(p) == 2:
            country = "US"
            break
    city = None
    if mode is not WorkMode.remote:
        places = [p for p in parts if p.lower() not in ("hybrid", "remote", "onsite", "on-site")]
        if places and places[0].lower() not in COUNTRIES and places[0].upper() not in US_STATES:
            city = places[0][:100]
    return mode, city, country


def seniority_of(title: str) -> Seniority | None:
    t = title.lower()
    for word, level in (
        ("intern", Seniority.intern),
        ("principal", Seniority.principal),
        ("staff", Seniority.lead),
        ("lead", Seniority.lead),
        ("senior", Seniority.senior),
        ("sr.", Seniority.senior),
        ("junior", Seniority.junior),
        ("new grad", Seniority.junior),
    ):
        if word in t:
            return level
    return None


@dataclass
class ImportResult:
    jobs: list[tuple[uuid.UUID, uuid.UUID]]  # (job_id, company_id)
    companies: int
    skipped_existing: bool = False


def _fetch(client: httpx.Client, board: str) -> tuple[str, list[dict[str, Any]]]:
    meta = client.get(f"{API}/{board}")
    name = meta.json().get("name", board.title()) if meta.status_code == 200 else board.title()
    r = client.get(f"{API}/{board}/jobs", params={"content": "true"})
    r.raise_for_status()
    jobs = [j for j in r.json().get("jobs", []) if TECH.search(j.get("title", ""))]
    return name, jobs


def run_import(
    limit: int, *, force: bool = False, client: httpx.Client | None = None
) -> ImportResult:
    import app.models  # noqa: F401  (registers every model so foreign keys resolve)

    engine = create_engine(get_settings().migration_database_url)  # owner: seeding step
    with Session(engine) as db:
        if not force and db.scalar(select(func.count()).where(Job.source == SOURCE)):
            return ImportResult(jobs=[], companies=0, skipped_existing=True)

        skills = db.execute(select(Skill.id, Skill.name, Skill.aliases)).all()
        lexicon = Lexicon.build((n, list(a or [])) for _, n, a in skills)
        skill_ids = {n.lower(): i for i, n, _ in skills}

        own = client is None
        client = client or httpx.Client(
            timeout=30, headers={"User-Agent": "CareerPilot job import"}
        )
        try:
            fetched = []
            for board in BOARDS:
                try:
                    fetched.append((board, *_fetch(client, board)))
                except httpx.HTTPError:
                    continue
        finally:
            if own:
                client.close()

        # Round-robin across companies so one large employer doesn't fill the import.
        picked: list[tuple[str, str, dict[str, Any]]] = []
        queues = [(b, n, list(js)) for b, n, js in fetched]
        while len(picked) < limit and any(q[2] for q in queues):
            for board, name, js in queues:
                if js and len(picked) < limit:
                    picked.append((board, name, js.pop(0)))

        companies: dict[str, Company] = {}
        out: list[tuple[uuid.UUID, uuid.UUID]] = []
        now = datetime.now(UTC)
        for board, name, raw in picked:
            url = raw.get("absolute_url")
            if not url or db.scalar(select(Job.id).where(Job.source_url == url)):
                continue
            company = companies.get(board) or db.scalar(
                select(Company).where(Company.slug == board)
            )
            if company is None:
                company = Company(
                    name=name[:200],
                    slug=board[:80],
                    description=f"Openings from {name}'s public careers page.",
                )
                db.add(company)
                db.flush()
            companies[board] = company

            description = to_markdown(raw.get("content", ""))
            mode, city, country = parse_location((raw.get("location") or {}).get("name", ""))
            proposal = extract_requirements(f"{raw.get('title', '')}\n\n{description}", lexicon)
            job = Job(
                company_id=company.id,
                title=raw.get("title", "Untitled role")[:200],
                description_md=description or f"See the full description on {name}'s careers page.",
                status=JobStatus.published,
                employment_type=EmploymentType.full_time,
                work_mode=mode,
                location_city=city,
                location_country=country,
                seniority=seniority_of(raw.get("title", "")),
                min_years=proposal.min_years,
                max_years=proposal.max_years,
                salary_visible=False,
                published_at=now,
                requirements_confirmed_at=now,
                source=SOURCE,
                source_url=url[:1000],
            )
            db.add(job)
            db.flush()
            seen: set[int] = set()
            for req in proposal.skills[:15]:
                sid = skill_ids.get(req.name.lower())
                if sid is None or sid in seen:
                    continue
                seen.add(sid)
                db.add(
                    JobSkill(
                        job_id=job.id,
                        skill_id=sid,
                        company_id=company.id,
                        importance=SkillImportance(req.importance),
                        min_years=req.min_years,
                    )
                )
            out.append((job.id, company.id))
        db.commit()
    engine.dispose()
    return ImportResult(jobs=out, companies=len(companies))
