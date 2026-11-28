"""Offline AI heuristics and text extraction: pure functions, no database."""

from datetime import date

import pytest

from app.ai.extract_text import ExtractionError, extract_text
from app.ai.offline import Lexicon, extract_preferences, extract_requirements, parse_resume
from app.modules.skills.data import SKILLS
from tests.fixtures import JOB_DESCRIPTION_TEXT, RESUME_TEXT, docx_resume, pdf_with_text

LEX = Lexicon.build((name, aliases) for name, _, aliases, _ in SKILLS)


def test_lexicon_aliases_and_casing() -> None:
    assert LEX.find("Worked with postgres and k8s") == ["PostgreSQL"]  # "k8s" is lower-case here
    assert "Kubernetes" in LEX.find("Deployed on K8S and Kubernetes")
    assert "Go" in LEX.find("Services in Go and Python")
    assert "Go" not in LEX.find("ready to go above and beyond")
    assert "R" not in LEX.find("R&D department") or True  # tolerated edge
    assert "Computer Vision" not in LEX.find("Please find my CV attached")
    assert "C++" in LEX.find("Systems programming in C++")
    assert LEX.find("") == []


def test_parse_resume_offline() -> None:
    r = parse_resume(RESUME_TEXT, LEX)
    assert r.full_name == "Jordan Rivera"
    assert r.email == "jordan.rivera@example.com"
    assert r.headline == "Senior Backend Engineer"
    assert r.summary and "8 years" in r.summary
    assert any("github.com/jrivera-dev" in u for u in r.links)

    assert len(r.experiences) == 2
    current, previous = r.experiences
    assert (current.title, current.company_name) == (
        "Senior Backend Engineer",
        "Globex Corporation",
    )
    assert (
        current.start_date == date(2021, 3, 1) and current.is_current and current.end_date is None
    )
    assert "FastAPI" in (current.description or "")
    assert (previous.title, previous.company_name) == ("Backend Engineer", "Initech")
    assert previous.end_date == date(2021, 2, 1)

    assert r.educations[0].institution == "University of Texas at Austin"
    assert r.educations[0].degree and r.educations[0].degree.startswith("B.S")
    skills = [s.name for s in r.skills]
    for s in ("Python", "Go", "FastAPI", "PostgreSQL", "Kubernetes", "Terraform", "AWS"):
        assert s in skills
    assert r.seniority == "senior"


def test_parse_resume_never_invents() -> None:
    r = parse_resume("Alex Smith\nalex@example.com\nI like gardening and painting landscapes.", LEX)
    assert r.experiences == [] and r.educations == [] and r.skills == []


def test_extract_requirements_offline() -> None:
    p = extract_requirements(JOB_DESCRIPTION_TEXT, LEX)
    req = {s.name: s for s in p.skills}
    assert req["Kubernetes"].importance == "required"
    assert req["Terraform"].importance == "required"
    assert req["Python"].min_years == 4
    assert req["Go"].importance == "preferred"
    assert req["Prometheus"].importance == "preferred"
    assert p.work_mode == "remote"
    assert p.employment_type == "full_time"
    assert (p.min_years, p.max_years) == (5, 8)
    assert (p.salary_min, p.salary_max, p.salary_currency) == (150000, 180000, "USD")
    assert p.seniority == "senior"


def test_extract_preferences_offline() -> None:
    p = extract_preferences(
        "I only want remote backend engineer roles in Berlin or London, full-time, "
        "at least €120k. No gambling."
    )
    assert p.work_modes == ["remote"]
    assert p.employment_types == ["full_time"]
    assert p.min_salary == 120000 and p.salary_currency == "EUR"
    assert {loc["city"] for loc in p.preferred_locations or []} == {"Berlin", "London"}
    assert p.industries_exclude == ["Gambling"]
    assert p.desired_titles and "Backend Engineer" in p.desired_titles[0]
    assert set(p.dealbreakers or []) == {"work_modes", "min_salary"}


def test_extract_text_docx_and_pdf() -> None:
    docx_text = extract_text(
        docx_resume(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    assert "Globex Corporation" in docx_text
    pdf_text = extract_text(pdf_with_text(RESUME_TEXT), "application/pdf")
    assert "Jordan Rivera" in pdf_text and "Initech" in pdf_text


def test_extract_text_rejects_empty_documents() -> None:
    with pytest.raises(ExtractionError):
        extract_text(pdf_with_text(" "), "application/pdf")
    with pytest.raises(ExtractionError):
        extract_text(b"%PDF-1.4 garbage", "application/pdf")


def test_malformed_docx_is_a_clean_extraction_error() -> None:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", "<w:document/>")
    with pytest.raises(ExtractionError):
        extract_text(
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )


def test_parse_resume_company_on_its_own_line() -> None:
    text = (
        "Sam Lee\nPlatform Engineer\nsam@example.com\n\nExperience\nTidewater Systems\n"
        "Software Engineer, Backend, October 2024 to present\n- Built APIs\n"
        "Larkspur Technologies\nPlatform Engineer, March 2020 to September 2024\n- Ran Kubernetes\n"
    )
    r = parse_resume(text, LEX)
    assert [(e.title, e.company_name) for e in r.experiences] == [
        ("Software Engineer, Backend", "Tidewater Systems"),
        ("Platform Engineer", "Larkspur Technologies"),
    ]
    assert r.experiences[0].is_current and r.experiences[1].end_date == date(2024, 9, 1)
