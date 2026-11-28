"""Synthetic documents for tests (no real people's data)."""

import io

RESUME_TEXT = """Jordan Rivera
Senior Backend Engineer
jordan.rivera@example.com | +1 512 555 0142 | github.com/jrivera-dev | linkedin.com/in/jordan-rivera

Summary
Backend engineer with 8 years building APIs and data platforms in Python and Go.

Experience
Senior Backend Engineer at Globex Corporation    Mar 2021 – Present
- Led migration of monolith to FastAPI microservices on Kubernetes
- Cut p95 latency 40% with PostgreSQL query tuning and Redis caching

Backend Engineer | Initech                       Jun 2017 - Feb 2021
- Built REST APIs in Django and Celery pipelines on AWS

Education
University of Texas at Austin
B.S. in Computer Science, 2013 - 2017

Skills
Python, Go, FastAPI, Django, PostgreSQL, Redis, Docker, k8s, AWS, Terraform
"""

JOB_DESCRIPTION_TEXT = """Senior Platform Engineer (Remote)

We're looking for an engineer with 5-8 years of experience to own our cloud platform.
Full-time position. Salary: $150k - $180k.

Requirements
- Strong Kubernetes and Terraform experience
- 4+ years of Python
- AWS in production

Nice to have
- Go
- Experience with Prometheus and Grafana
"""


def docx_resume(text: str = RESUME_TEXT) -> bytes:
    import docx

    doc = docx.Document()
    for line in text.splitlines():
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def pdf_with_text(text: str) -> bytes:
    """A minimal valid single-page PDF that renders `text` (one line per text line)."""

    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    lines = [esc(line.encode("latin-1", "replace").decode("latin-1")) for line in text.splitlines()]
    ops = ["BT", "/F1 10 Tf", "12 TL", "50 780 Td"]
    for line in lines:
        ops.append(f"({line}) Tj T*")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{i} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()
