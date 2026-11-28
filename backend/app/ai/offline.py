"""Deterministic offline implementations of the AI tasks.

Used when no LLM is configured, or when a candidate has not consented to AI processing
(so their resume never leaves the server). Lower recall than an LLM, but never invents data:
every value is lifted from the text, and every skill comes from the taxonomy.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from app.ai.schemas import (
    ExtractedRequirement,
    JobRequirementsProposal,
    ParsedEducation,
    ParsedExperience,
    ParsedResume,
    ParsedSkill,
    PreferencePatch,
)
from app.core.enums import EmploymentType, Seniority, SkillImportance, WorkMode

# ------------------------------------------------------------------ skill lexicon

# Terms that are ordinary English words: only match them with their canonical casing.
_CASE_SENSITIVE = {
    "go",
    "r",
    "c",
    "rest",
    "spark",
    "excel",
    "sales",
    "agile",
    "swift",
    "rust",
    "dart",
}
# Aliases that collide with everyday resume words (e.g. "CV" = curriculum vitae).
_AMBIGUOUS_ALIASES = {
    "cv",
    "pm",
    "sh",
    "tf",
    "dl",
    "ts",
    "ga4",
    "next",
    "node",
    "spring",
    "rails",
    "elastic",
}


@dataclass(frozen=True)
class Lexicon:
    """term (lower-case) -> canonical skill name, plus compiled patterns."""

    terms: dict[str, str]

    @classmethod
    def build(cls, skills: Iterable[tuple[str, list[str]]]) -> "Lexicon":
        terms: dict[str, str] = {}
        for name, aliases in skills:
            for t in [name, *aliases]:
                t = t.strip()
                if len(t) >= 1:
                    terms.setdefault(t.lower(), name)
        return cls(terms)

    def find(self, text: str) -> list[str]:
        """Canonical skill names mentioned in text, in order of first appearance."""
        hits: dict[str, int] = {}
        lower = text.lower()
        for term, name in self.terms.items():
            is_name = term == name.lower()
            if term in _AMBIGUOUS_ALIASES and not is_name:
                continue
            if is_name and (term in _CASE_SENSITIVE or len(term) <= 2):
                # Ordinary words / single letters: only the canonical spelling ("Go", "R").
                m = re.search(rf"(?<![A-Za-z0-9+#.]){re.escape(name)}(?![A-Za-z0-9+#])", text)
            elif not is_name and (term in _CASE_SENSITIVE or len(term) <= 3):
                # Short aliases are acronyms: match upper-case only ("UI", "K8S", "REST").
                m = re.search(
                    rf"(?<![A-Za-z0-9+#.]){re.escape(term.upper())}(?![A-Za-z0-9+#])", text
                )
            else:
                if term not in lower:
                    continue
                m = re.search(rf"(?<![a-z0-9+#]){re.escape(term)}(?![a-z0-9+#])", lower)
            if m and (name not in hits or m.start() < hits[name]):
                hits[name] = m.start()
        return [n for n, _ in sorted(hits.items(), key=lambda kv: kv[1])]


# ------------------------------------------------------------------ dates

_MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"],
        start=1,
    )
}
_MONTH_RE = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_POINT = rf"(?:{_MONTH_RE}\s+\d{{4}}|\d{{1,2}}/\d{{4}}|\d{{4}})"
_RANGE = re.compile(
    rf"(?P<start>{_POINT})\s*(?:-|–|—|to|until)\s*(?P<end>{_POINT}|present|current|now|today)",
    re.IGNORECASE,
)


def _parse_point(s: str) -> date | None:
    s = s.strip().lower().rstrip(".")
    if s in ("present", "current", "now", "today"):
        return None
    if m := re.match(r"(\d{1,2})/(\d{4})", s):
        return date(int(m.group(2)), max(1, min(12, int(m.group(1)))), 1)
    if m := re.match(rf"({_MONTH_RE})\s+(\d{{4}})", s):
        return date(int(m.group(2)), _MONTHS[m.group(1)[:3]], 1)
    if re.fullmatch(r"\d{4}", s):
        return date(int(s), 1, 1)
    return None


# ------------------------------------------------------------------ resume

_SECTION = re.compile(
    r"^\s*(?P<h>professional summary|summary|profile|about me|objective|work experience|"
    r"professional experience|experience|employment history|work history|education|"
    r"technical skills|skills|core competencies|certifications|projects|languages|interests)\s*:?\s*$",
    re.IGNORECASE,
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
_URL = re.compile(
    r"(?:https?://)?(?:www\.)?(?:linkedin\.com|github\.com|gitlab\.com)/[\w\-./]+|https?://[\w\-./]+"
)
_DEGREE = re.compile(
    r"\b(Ph\.?D|Doctor(?:ate)?|M\.?B\.?A|M\.?Sc?|Master(?:'s)?(?: of [A-Z][\w ]+)?|B\.?Sc?|B\.?A|B\.?Eng|"
    r"B\.?Tech|M\.?Tech|Bachelor(?:'s)?(?: of [A-Z][\w ]+)?|Associate(?:'s)?)\b",
)
_INSTITUTION = re.compile(
    r"(University|College|Institute|School|Academy|Polytechnic)", re.IGNORECASE
)


def _sections(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"_head": []}
    current = "_head"
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if m := _SECTION.match(line):
            h = m.group("h").lower()
            current = (
                "summary"
                if h in ("summary", "professional summary", "profile", "about me", "objective")
                else "experience"
                if "experience" in h or "history" in h
                else "education"
                if h == "education"
                else "skills"
                if "skill" in h or "competenc" in h
                else "other"
            )
            out.setdefault(current, [])
            continue
        out.setdefault(current, []).append(line)
    return out


def _split_title_company(line: str) -> tuple[str, str]:
    line = line.strip(" ,|–—-·•")
    for sep in (" at ", " @ ", " | ", " — ", " – ", " - ", ", "):
        if sep in line:
            a, b = line.split(sep, 1)
            return a.strip(" ,|–—-·•"), b.strip(" ,|–—-·•")
    return line, ""


def _experiences(lines: list[str]) -> list[ParsedExperience]:
    items: list[ParsedExperience] = []
    current: dict[str, object] | None = None
    desc: list[str] = []

    def flush() -> None:
        if current and current.get("title"):
            current["description"] = "\n".join(desc)[:800] or None
            items.append(ParsedExperience.model_validate(current))

    prev_line = ""
    for line in lines:
        m = _RANGE.search(line)
        if m:
            flush()
            desc = []
            start, end_raw = _parse_point(m.group("start")), m.group("end")
            end = _parse_point(end_raw)
            before = line[: m.start()].rstrip()
            rest = (before + line[m.end() :]).strip(" ,|–—-·•()")
            if (
                before.endswith((",", "|", "–", "—", "-"))
                and prev_line
                and not _RANGE.search(prev_line)
                and not prev_line.lstrip().startswith(("-", "•", "*"))
            ):
                # "Company" on its own line, then "Title, Mar 2020 - Present": titles may
                # contain commas ("Software Engineer, Backend"), so keep the title whole.
                title, company = rest, prev_line.strip(" ,|–—-·•")
            elif not rest and prev_line:
                title, company = _split_title_company(prev_line)
            else:
                title, company = _split_title_company(rest)
            current = {
                "title": title[:200] or "Role",
                "company_name": (company or "Unknown company")[:200],
                "start_date": start,
                "end_date": end,
                "is_current": end is None,
            }
        elif current is not None:
            desc.append(line.lstrip("•-* "))
        prev_line = line
    flush()
    return items


def _educations(lines: list[str]) -> list[ParsedEducation]:
    out: list[ParsedEducation] = []
    for i, line in enumerate(lines):
        if not _INSTITUTION.search(line):
            continue
        ctx = " ".join(lines[max(0, i - 1) : i + 2])
        degree = _DEGREE.search(ctx)
        years = [int(y) for y in re.findall(r"\b(19[6-9]\d|20[0-4]\d)\b", ctx)]
        inst = re.split(r"[,|–—]| - ", line)[0].strip()
        field = None
        if degree and (fm := re.search(r"\bin ([A-Z][\w &]+)", ctx)):
            field = fm.group(1).strip()[:150]
        out.append(
            ParsedEducation(
                institution=inst[:200],
                degree=degree.group(0) if degree else None,
                field_of_study=field,
                start_date=date(min(years), 1, 1) if len(years) >= 2 else None,
                end_date=date(max(years), 1, 1) if years else None,
            )
        )
    return out[:10]


def _seniority_from(titles: list[str], years: float) -> Seniority | None:
    joined = " ".join(titles).lower()
    for kw, level in (
        ("chief", Seniority.executive),
        ("vp", Seniority.executive),
        ("director", Seniority.executive),
        ("principal", Seniority.principal),
        ("staff", Seniority.principal),
        ("lead", Seniority.lead),
        ("head of", Seniority.lead),
        ("manager", Seniority.lead),
        ("senior", Seniority.senior),
        ("sr.", Seniority.senior),
        ("junior", Seniority.junior),
        ("jr", Seniority.junior),
        ("intern", Seniority.intern),
    ):
        if re.search(rf"\b{re.escape(kw)}\b", joined):
            return level
    if years >= 8:
        return Seniority.senior
    if years >= 3:
        return Seniority.mid
    if years > 0:
        return Seniority.junior
    return None


def parse_resume(text: str, lexicon: Lexicon) -> ParsedResume:
    sec = _sections(text)
    head = sec.get("_head", [])
    email = _EMAIL.search(text)
    phone = _PHONE.search("\n".join(head[:8])) or _PHONE.search(text[:600])
    links = list(dict.fromkeys(u.rstrip(".,") for u in _URL.findall(text)))[:10]

    name = None
    for line in head[:3]:
        words = line.split()
        if 2 <= len(words) <= 4 and all(
            w[:1].isupper() and w.replace("-", "").replace("'", "").isalpha() for w in words
        ):
            name = line
            break
    headline = None
    for line in head[1:5]:
        if (
            line != name
            and not _EMAIL.search(line)
            and not _PHONE.search(line)
            and len(line) <= 120
            and not _URL.search(line)
        ):
            headline = line
            break

    exps = _experiences(sec.get("experience") or head[3:])
    edus = _educations(sec.get("education", []))
    summary = " ".join(sec.get("summary", []))[:1200] or None

    skills_text = "\n".join(sec.get("skills", [])) or text
    names = lexicon.find(skills_text)
    for n in lexicon.find(text):
        if n not in names:
            names.append(n)

    total_years = 0.0
    if exps:
        today = date.today()
        starts = [e.start_date for e in exps if e.start_date]
        if starts:
            total_years = round(
                sum(((e.end_date or today) - e.start_date).days for e in exps if e.start_date)
                / 365.25,
                1,
            )
    return ParsedResume(
        full_name=name,
        email=email.group(0) if email else None,
        phone=phone.group(0).strip() if phone else None,
        headline=headline,
        summary=summary,
        links=links,
        experiences=exps[:30],
        educations=edus,
        skills=[ParsedSkill(name=n) for n in names[:40]],
        seniority=_seniority_from([e.title for e in exps], total_years),
    )


# ------------------------------------------------------------------ job descriptions

_PREFERRED_HEAD = re.compile(
    r"(nice to have|nice-to-have|bonus|preferred|plus|desirable|would be great)", re.I
)
_REQUIRED_HEAD = re.compile(
    r"(requirements|what you('ll| will) bring|must have|qualifications|you have)", re.I
)
_YEARS = re.compile(r"(\d{1,2})\s*(?:\+|-\s*(\d{1,2}))?\s*(?:\+)?\s*years?", re.I)
_SALARY = re.compile(
    r"(?P<cur>[$€£])\s?(?P<a>\d{2,3}(?:[,.]\d{3})?)\s?(?P<ka>[kK])?\s*(?:-|–|to)\s*[$€£]?\s?(?P<b>\d{2,3}(?:[,.]\d{3})?)\s?(?P<kb>[kK])?"
)
_CURRENCY = {"$": "USD", "€": "EUR", "£": "GBP"}


def _amount(num: str, k: str | None) -> int:
    v = int(num.replace(",", "").replace(".", ""))
    return v * 1000 if k or v < 1000 else v


def extract_requirements(text: str, lexicon: Lexicon) -> JobRequirementsProposal:
    found: dict[str, ExtractedRequirement] = {}
    mode = SkillImportance.required
    for line in text.splitlines():
        stripped = line.strip().strip("#*: ")
        if _PREFERRED_HEAD.search(stripped) and len(stripped) < 60:
            mode = SkillImportance.preferred
        elif _REQUIRED_HEAD.search(stripped) and len(stripped) < 60:
            mode = SkillImportance.required
        inline_pref = bool(_PREFERRED_HEAD.search(line))
        for name in lexicon.find(line):
            importance = (
                SkillImportance.preferred
                if (mode is SkillImportance.preferred or inline_pref)
                else SkillImportance.required
            )
            years = None
            if (ym := _YEARS.search(line)) and len(lexicon.find(line)) == 1:
                years = float(ym.group(1))
            if name not in found or (
                found[name].importance is SkillImportance.preferred
                and importance is SkillImportance.required
            ):
                found[name] = ExtractedRequirement(
                    name=name, importance=importance, min_years=years
                )

    lower = text.lower()
    work_mode = (
        WorkMode.remote
        if re.search(r"\b(fully remote|remote[- ]first|remote)\b", lower)
        and "not remote" not in lower
        else WorkMode.hybrid
        if "hybrid" in lower
        else WorkMode.onsite
        if re.search(r"\b(on-?site|in[- ]office)\b", lower)
        else None
    )
    employment = (
        EmploymentType.contract
        if re.search(r"\b(contract|freelance)\b", lower)
        else EmploymentType.part_time
        if "part-time" in lower or "part time" in lower
        else EmploymentType.internship
        if "internship" in lower
        else EmploymentType.full_time
        if "full-time" in lower or "full time" in lower
        else None
    )
    min_years = max_years = None
    for m in _YEARS.finditer(text):
        if m.group(2):
            min_years, max_years = float(m.group(1)), float(m.group(2))
            break
        if min_years is None:
            min_years = float(m.group(1))
    sal = _SALARY.search(text)
    seniority = _seniority_from([text.splitlines()[0] if text else ""], 0)
    return JobRequirementsProposal(
        skills=list(found.values())[:25],
        seniority=seniority,
        min_years=min_years,
        max_years=max_years,
        work_mode=work_mode,
        employment_type=employment,
        salary_min=_amount(sal.group("a"), sal.group("ka")) if sal else None,
        salary_max=_amount(sal.group("b"), sal.group("kb") or sal.group("ka")) if sal else None,
        salary_currency=_CURRENCY[sal.group("cur")] if sal else None,
    )


def generate_description(
    title: str,
    company: str,
    brief: str,
    skills: list[str],
    work_mode: str | None,
    seniority: str | None,
) -> str:
    level = f"{seniority} " if seniority else ""
    mode = {"remote": "fully remote", "hybrid": "hybrid", "onsite": "on-site"}.get(
        work_mode or "", ""
    )
    brief_line = brief.strip().rstrip(".") + "." if brief.strip() else ""
    must = skills[:5] or ["Strong fundamentals in your field"]
    return "\n".join(
        [
            f"{company} is hiring a {level}{title}{f' ({mode})' if mode else ''}. {brief_line}".strip(),
            "",
            "## What you'll do",
            f"- Own meaningful parts of our work as a {title}",
            "- Collaborate closely with product, design and engineering",
            "- Ship iteratively and measure the impact of what you build",
            "- Raise the bar on quality through reviews and shared practices",
            "",
            "## What you'll bring",
            *[f"- Experience with {s}" for s in must],
            "- Clear written and verbal communication",
            "",
            "## Why join us",
            f"- Join {company} at an exciting stage",
            "- Supportive team that values learning and ownership",
        ]
    )


# ------------------------------------------------------------------ preferences

_COUNTRIES = {
    "united states": "US",
    "usa": "US",
    "us": "US",
    "america": "US",
    "canada": "CA",
    "germany": "DE",
    "uk": "GB",
    "united kingdom": "GB",
    "england": "GB",
    "india": "IN",
    "france": "FR",
    "spain": "ES",
    "netherlands": "NL",
    "ireland": "IE",
    "australia": "AU",
    "singapore": "SG",
    "remote": "",
}
_CITIES = {
    "berlin": "DE",
    "munich": "DE",
    "london": "GB",
    "paris": "FR",
    "amsterdam": "NL",
    "dublin": "IE",
    "new york": "US",
    "nyc": "US",
    "san francisco": "US",
    "austin": "US",
    "seattle": "US",
    "boston": "US",
    "toronto": "CA",
    "bangalore": "IN",
    "bengaluru": "IN",
    "mumbai": "IN",
    "delhi": "IN",
    "pune": "IN",
    "hyderabad": "IN",
    "singapore": "SG",
    "sydney": "AU",
    "madrid": "ES",
}


def extract_preferences(text: str) -> PreferencePatch:
    lower = text.lower()
    modes: list[WorkMode] = [
        m for m in WorkMode if re.search(rf"\b{m.value}\b", lower.replace("on-site", "onsite"))
    ]
    only = bool(
        re.search(r"\b(only|must|strictly|non-negotiable|won't consider|no office)\b", lower)
    )
    emp: list[EmploymentType] = []
    for et, pat in (
        (EmploymentType.full_time, r"full[- ]time"),
        (EmploymentType.part_time, r"part[- ]time"),
        (EmploymentType.contract, r"\bcontract"),
        (EmploymentType.internship, r"internship"),
    ):
        if re.search(pat, lower):
            emp.append(et)
    salary = None
    currency = None
    if m := re.search(r"([$€£])?\s?(\d{2,3}(?:,\d{3})?)\s?([kK])?(?:\s?(usd|eur|gbp|inr))?", text):
        if m.group(3) or m.group(1) or m.group(4):
            salary = _amount(m.group(2), m.group(3))
            currency = (m.group(4) or "").upper() or _CURRENCY.get(m.group(1) or "", None)
    excludes = [
        w.strip().title()
        for w in re.findall(
            r"(?:no|not|avoid|exclude|never)\s+([a-z][a-z /&-]{2,30}?)(?:\s+(?:companies|industry|roles))?(?:[.,;]|$)",
            lower,
        )
        if w.strip() not in ("office", "travel")
    ][:5]
    titles = [
        t.strip().title()
        for t in re.findall(
            r"([a-z][a-z ]{2,40}?(?:engineer|developer|designer|manager|scientist|analyst|architect))",
            lower,
        )
    ][:5]
    locations: list[dict[str, str | None]] = []
    for city, cc in _CITIES.items():
        if re.search(rf"\b{city}\b", lower):
            locations.append({"city": city.title(), "country": cc})
    for country, cc in _COUNTRIES.items():
        if (
            cc
            and re.search(rf"\b{re.escape(country)}\b", lower)
            and not any(loc["country"] == cc for loc in locations)
        ):
            locations.append({"city": None, "country": cc})
    dealbreakers = []
    if only and modes:
        dealbreakers.append("work_modes")
    if salary and re.search(r"(at least|minimum|min\.?|no less than)", lower):
        dealbreakers.append("min_salary")
    return PreferencePatch(
        desired_titles=list(dict.fromkeys(titles)) or None,
        work_modes=modes or None,
        preferred_locations=locations[:5] or None,
        willing_to_relocate=True
        if "relocat" in lower and "not relocat" not in lower and "no relocat" not in lower
        else None,
        min_salary=salary,
        salary_currency=currency,
        employment_types=emp or None,
        industries_exclude=excludes or None,
        dealbreakers=dealbreakers or None,  # type: ignore[arg-type]
    )
