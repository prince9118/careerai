"""Deterministic synthetic people, companies, jobs, resumes and job descriptions.

Used for the evaluation suites (with gold labels) and for demo seed data. Everything is
fictional: names come from small lists of common given/family names, companies are invented.
"""

import random
from dataclasses import dataclass, field
from datetime import date
from typing import TypedDict


class Family(TypedDict):
    titles: list[str]
    core: list[str]
    optional: list[str]
    adjacent: list[str]


FAMILIES: dict[str, Family] = {
    "backend": {
        "titles": [
            "Backend Engineer",
            "Software Engineer, Backend",
            "Platform Engineer",
            "API Engineer",
        ],
        "core": [
            "Python",
            "PostgreSQL",
            "REST APIs",
            "Docker",
            "Redis",
            "Go",
            "Java",
            "Microservices",
        ],
        "optional": [
            "Kubernetes",
            "AWS",
            "Kafka",
            "GraphQL",
            "Terraform",
            "Django",
            "FastAPI",
            "gRPC",
        ],
        "adjacent": ["devops", "data"],
    },
    "frontend": {
        "titles": [
            "Frontend Engineer",
            "UI Engineer",
            "Web Developer",
            "Software Engineer, Frontend",
        ],
        "core": ["JavaScript", "TypeScript", "React", "HTML", "CSS", "Next.js"],
        "optional": [
            "Redux",
            "Tailwind CSS",
            "GraphQL",
            "Jest",
            "Playwright",
            "Accessibility",
            "Vue.js",
        ],
        "adjacent": ["mobile", "design"],
    },
    "data": {
        "titles": ["Data Engineer", "Analytics Engineer", "Big Data Engineer"],
        "core": ["Python", "SQL", "Apache Spark", "Apache Airflow", "dbt", "Snowflake", "ETL"],
        "optional": ["Apache Kafka", "BigQuery", "AWS", "Pandas", "Tableau", "Redshift"],
        "adjacent": ["backend", "ml"],
    },
    "ml": {
        "titles": ["Machine Learning Engineer", "Data Scientist", "Applied Scientist"],
        "core": ["Python", "Machine Learning", "PyTorch", "scikit-learn", "Statistics", "Pandas"],
        "optional": [
            "TensorFlow",
            "Natural Language Processing",
            "MLOps",
            "Large Language Models",
            "SQL",
            "Docker",
        ],
        "adjacent": ["data", "backend"],
    },
    "devops": {
        "titles": ["DevOps Engineer", "Site Reliability Engineer", "Cloud Engineer"],
        "core": ["Kubernetes", "Terraform", "AWS", "Docker", "Linux", "CI/CD"],
        "optional": ["Prometheus", "Grafana", "Helm", "Ansible", "Go", "Python", "Google Cloud"],
        "adjacent": ["backend"],
    },
    "mobile": {
        "titles": ["Mobile Engineer", "iOS Engineer", "Android Engineer"],
        "core": ["Swift", "Kotlin", "iOS", "Android", "React Native"],
        "optional": ["Flutter", "SwiftUI", "REST APIs", "TypeScript", "CI/CD"],
        "adjacent": ["frontend"],
    },
    "design": {
        "titles": ["Product Designer", "UX Designer", "UI Designer"],
        "core": ["Figma", "UX Design", "UI Design", "Prototyping", "User Research"],
        "optional": ["Design Systems", "Accessibility", "HTML", "CSS"],
        "adjacent": ["frontend", "product"],
    },
    "product": {
        "titles": ["Product Manager", "Technical Product Manager", "Product Owner"],
        "core": ["Product Management", "Product Roadmapping", "Stakeholder Management", "Agile"],
        "optional": ["A/B Testing", "SQL", "User Research", "Data Analysis", "Communication"],
        "adjacent": ["design"],
    },
}
SENIORITY_BY_YEARS = [(0, "junior"), (3, "mid"), (6, "senior"), (10, "lead"), (14, "principal")]
GIVEN = [
    "Alex",
    "Priya",
    "Jordan",
    "Mei",
    "Samuel",
    "Aisha",
    "Lucas",
    "Sofia",
    "Daniel",
    "Hana",
    "Omar",
    "Elena",
    "Noah",
    "Fatima",
    "Ethan",
    "Yuki",
    "Mateo",
    "Zara",
    "Liam",
    "Amara",
    "Ravi",
    "Chloe",
    "Kofi",
    "Ingrid",
    "Diego",
    "Leila",
    "Tomas",
    "Nadia",
    "Arjun",
    "Grace",
]
FAMILY_NAMES = [
    "Rivera",
    "Patel",
    "Kim",
    "Okafor",
    "Novak",
    "Chen",
    "Schmidt",
    "Haddad",
    "Silva",
    "Ivanova",
    "Nguyen",
    "Kowalski",
    "Mensah",
    "Larsen",
    "Garcia",
    "Tanaka",
    "Ali",
    "Brown",
    "Rossi",
    "Singh",
]
COMPANY_WORDS = [
    "Northwind",
    "Bluefin",
    "Larkspur",
    "Copperleaf",
    "Quantix",
    "Brightline",
    "Halcyon",
    "Meridian",
    "Pinecrest",
    "Solstice",
    "Tidewater",
    "Vantage",
]
INDUSTRIES = [
    "Fintech",
    "Healthcare",
    "E-commerce",
    "Software",
    "Logistics",
    "Media",
    "Education",
    "Gaming",
]
PLACES = [
    ("Austin", "US"),
    ("New York", "US"),
    ("Seattle", "US"),
    ("San Francisco", "US"),
    ("Berlin", "DE"),
    ("London", "GB"),
    ("Bengaluru", "IN"),
    ("Toronto", "CA"),
    ("Amsterdam", "NL"),
]
SALARY_BY_LEVEL = {
    "junior": 85_000,
    "mid": 115_000,
    "senior": 150_000,
    "lead": 175_000,
    "principal": 200_000,
}
LEVELS = ["intern", "junior", "mid", "senior", "lead", "principal", "executive"]


def seniority_for(years: float) -> str:
    level = "junior"
    for threshold, name in SENIORITY_BY_YEARS:
        if years >= threshold:
            level = name
    return level


@dataclass
class SynthExperience:
    title: str
    company: str
    industry: str
    start: date
    end: date | None
    bullets: list[str]


@dataclass
class SynthCandidate:
    key: str
    name: str
    email: str
    family: str
    years: float
    seniority: str
    skills: dict[str, float]  # name -> years
    experiences: list[SynthExperience]
    school: str
    degree: str
    city: str
    country: str
    work_modes: list[str]
    min_salary: int
    dealbreakers: list[str] = field(default_factory=list)
    discoverable: bool = True
    layout: int = 0

    @property
    def desired_title(self) -> str:
        return self.experiences[0].title if self.experiences else "Engineer"


@dataclass
class SynthCompany:
    name: str
    slug_hint: str
    industry: str
    size: str
    city: str
    country: str


@dataclass
class SynthJob:
    key: str
    company: SynthCompany
    family: str
    title: str
    seniority: str
    required: list[str]
    preferred: list[str]
    min_years: int
    max_years: int
    work_mode: str
    city: str | None
    country: str | None
    salary_min: int
    salary_max: int
    min_years_by_skill: dict[str, int] = field(default_factory=dict)
    layout: int = 0


class Synth:
    def __init__(self, seed: int = 7) -> None:
        self.r = random.Random(seed)

    # ------------------------------------------------------------------ people

    def candidate(self, i: int, family: str | None = None) -> SynthCandidate:
        r = self.r
        family = family or r.choice(list(FAMILIES))
        fam = FAMILIES[family]
        years = round(r.uniform(1, 16), 1)
        level = seniority_for(years)
        core = list(fam["core"])
        optional = list(fam["optional"])
        n_core = min(len(core), r.randint(3, 6))
        chosen = r.sample(core, n_core) + r.sample(optional, r.randint(0, 3))
        adjacent = r.choice(fam["adjacent"])
        if r.random() < 0.3:
            chosen.append(r.choice(list(FAMILIES[adjacent]["core"])))
        skills = {s: round(min(years, r.uniform(1, years + 0.5)), 1) for s in dict.fromkeys(chosen)}
        name = f"{r.choice(GIVEN)} {r.choice(FAMILY_NAMES)}"
        city, country = r.choice(PLACES)

        exps: list[SynthExperience] = []
        end: date | None = None
        remaining = years
        cursor = date(2026, 10, 1)
        titles = list(fam["titles"])
        while remaining > 0.5 and len(exps) < 4:
            span = min(remaining, round(r.uniform(1.5, 5), 1))
            # Whole-month arithmetic: each role spans at least 6 months and ends the month
            # before the next (more recent) one starts.
            months = max(6, round(span * 12))
            idx = cursor.year * 12 + cursor.month - 1 - months
            start = date(idx // 12, idx % 12 + 1, 1)
            prefix = "Senior " if level in ("senior", "lead", "principal") and not exps else ""
            company = f"{r.choice(COMPANY_WORDS)} {r.choice(['Labs', 'Systems', 'Group', 'Technologies', 'Inc'])}"
            sk = r.sample(list(skills), min(3, len(skills)))
            exps.append(
                SynthExperience(
                    title=f"{prefix}{r.choice(titles)}".replace("Senior Senior", "Senior"),
                    company=company,
                    industry=r.choice(INDUSTRIES),
                    start=start,
                    end=end,
                    bullets=[
                        f"Built and maintained systems using {sk[0]}"
                        + (f" and {sk[1]}" if len(sk) > 1 else ""),
                        f"Improved reliability and delivery speed{f' with {sk[2]}' if len(sk) > 2 else ''}",
                        "Collaborated with product and design on roadmap priorities",
                    ],
                )
            )
            cursor = date(start.year, start.month, 1)
            prev = start.year * 12 + start.month - 2
            end = date(prev // 12, prev % 12 + 1, 1)
            remaining -= span
        modes = r.choice(
            [
                ["remote"],
                ["remote", "hybrid"],
                ["hybrid", "onsite"],
                ["remote", "hybrid", "onsite"],
                [],
            ]
        )
        dealbreakers = ["work_modes"] if modes == ["remote"] and r.random() < 0.6 else []
        return SynthCandidate(
            key=f"cand-{i:03d}",
            name=name,
            email=f"{name.lower().replace(' ', '.')}.{i}@example.com",
            family=family,
            years=years,
            seniority=level,
            skills=skills,
            experiences=exps,
            school=r.choice(
                [
                    "University of Texas at Austin",
                    "Technical University of Munich",
                    "University of Toronto",
                    "Indian Institute of Technology Bombay",
                    "University College London",
                    "Georgia Institute of Technology",
                ]
            ),
            degree=r.choice(
                [
                    "B.S. in Computer Science",
                    "BSc in Software Engineering",
                    "M.S. in Computer Science",
                    "B.A. in Design",
                    "MSc in Data Science",
                ]
            ),
            city=city,
            country=country,
            work_modes=modes,
            min_salary=int(
                SALARY_BY_LEVEL.get(level, 120_000) * r.uniform(0.9, 1.1) // 1000 * 1000
            ),
            dealbreakers=dealbreakers,
            discoverable=r.random() < 0.85,
            layout=r.randint(0, 2),
        )

    def company(self, i: int) -> SynthCompany:
        r = self.r
        word = COMPANY_WORDS[i % len(COMPANY_WORDS)]
        city, country = r.choice(PLACES)
        return SynthCompany(
            name=f"{word} {r.choice(['Labs', 'Systems', 'Health', 'Pay', 'Cloud'])}",
            slug_hint=word.lower(),
            industry=r.choice(INDUSTRIES),
            size=r.choice(["11-50", "51-200", "201-500", "501-1000"]),
            city=city,
            country=country,
        )

    def job(self, i: int, company: SynthCompany, family: str | None = None) -> SynthJob:
        r = self.r
        family = family or r.choice(list(FAMILIES))
        fam = FAMILIES[family]
        level = r.choice(["junior", "mid", "senior", "senior", "lead"])
        lo = {"junior": 0, "mid": 2, "senior": 5, "lead": 8}[level]
        core = list(fam["core"])
        required = r.sample(core, min(len(core), r.randint(3, 5)))
        preferred = r.sample([s for s in fam["optional"] if s not in required], r.randint(1, 3))
        mode = r.choice(["remote", "remote", "hybrid", "onsite"])
        prefix = {"junior": "Junior ", "mid": "", "senior": "Senior ", "lead": "Lead "}[level]
        base = SALARY_BY_LEVEL.get(level, 120_000)
        by_skill = {required[0]: max(1, lo - 1)} if lo and r.random() < 0.6 else {}
        return SynthJob(
            key=f"job-{i:03d}",
            company=company,
            family=family,
            title=f"{prefix}{r.choice(list(fam['titles']))}",
            seniority=level,
            required=required,
            preferred=preferred,
            min_years=lo,
            max_years=lo + r.randint(3, 6),
            work_mode=mode,
            city=None if mode == "remote" else company.city,
            country=None if mode == "remote" else company.country,
            salary_min=int(base * 0.9 // 1000 * 1000),
            salary_max=int(base * 1.15 // 1000 * 1000),
            min_years_by_skill=by_skill,
            layout=r.randint(0, 2),
        )

    # ------------------------------------------------------------------ documents


def _fmt_date(d: date | None, style: int) -> str:
    if d is None:
        return ["Present", "Current", "present"][style % 3]
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    long_months = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]
    return [
        f"{months[d.month - 1]} {d.year}",
        f"{d.month:02d}/{d.year}",
        f"{long_months[d.month - 1]} {d.year}",
    ][style % 3]


def resume_text(c: SynthCandidate) -> str:
    sep = [" – ", " - ", " to "][c.layout]
    head_sk = ["Skills", "Technical Skills", "Core Competencies"][c.layout]
    lines = [
        c.name,
        f"{c.seniority.title() if c.seniority != 'mid' else ''} {c.desired_title}".strip(),
        f"{c.email} | +1 512 555 01{int(c.key[-2:]):02d} | {c.city}, {c.country}",
        "",
        ["Summary", "Profile", "Professional Summary"][c.layout],
        f"{c.desired_title} with {c.years:g} years of experience building products with "
        + ", ".join(list(c.skills)[:3])
        + ".",
        "",
        ["Experience", "Work Experience", "Professional Experience"][c.layout],
    ]
    for e in c.experiences:
        period = f"{_fmt_date(e.start, c.layout)}{sep}{_fmt_date(e.end, c.layout)}"
        if c.layout == 0:
            lines.append(f"{e.title} at {e.company}    {period}")
        elif c.layout == 1:
            lines.append(f"{e.title} | {e.company}    {period}")
        else:
            lines += [e.company, f"{e.title}, {period}"]
        lines += [f"- {b}" for b in e.bullets]
    lines += [
        "",
        "Education",
        c.school,
        f"{c.degree}, {c.experiences[-1].start.year - 4 if c.experiences else 2015}"
        f" - {c.experiences[-1].start.year if c.experiences else 2019}",
        "",
        head_sk,
        ", ".join(c.skills),
    ]
    return "\n".join(lines)


def job_description(j: SynthJob) -> str:
    mode = {
        "remote": "fully remote",
        "hybrid": f"hybrid in {j.city}",
        "onsite": f"on-site in {j.city}",
    }[j.work_mode]
    req_head = ["Requirements", "What you'll bring", "Qualifications"][j.layout]
    pref_head = ["Nice to have", "Bonus points", "Preferred qualifications"][j.layout]
    lines = [
        f"## {j.title}",
        "",
        f"{j.company.name} is hiring a {j.title} to join our {j.company.industry.lower()} team. "
        f"This role is {mode}, full-time.",
        "",
        "## What you'll do",
        "- Design, build and operate production systems",
        "- Partner with product, design and data teams",
        "- Raise the bar on quality and reliability",
        "",
        f"## {req_head}",
        f"- {j.min_years}-{j.max_years} years of relevant experience",
    ]
    for s in j.required:
        extra = j.min_years_by_skill.get(s)
        lines.append(f"- {extra}+ years of {s}" if extra else f"- Solid experience with {s}")
    lines += [
        "",
        f"## {pref_head}",
        *[f"- {s}" for s in j.preferred],
        "",
        f"Compensation: ${j.salary_min // 1000}k - ${j.salary_max // 1000}k.",
    ]
    return "\n".join(lines)


def relevance(c: SynthCandidate, j: SynthJob) -> int:
    """Gold relevance 0-3 from a recruiter-style rubric (independent of embeddings)."""
    if "work_modes" in c.dealbreakers and c.work_modes and j.work_mode not in c.work_modes:
        return 0
    req = set(j.required)
    coverage = len(req & set(c.skills)) / len(req)
    gap = abs(LEVELS.index(c.seniority) - LEVELS.index(j.seniority))
    same = c.family == j.family
    adjacent = j.family in FAMILIES[c.family]["adjacent"]
    if same and coverage >= 0.7 and gap <= 1:
        return 3
    if same and coverage >= 0.4:
        return 2
    if (same or adjacent) and coverage >= 0.25:
        return 1
    return 0
