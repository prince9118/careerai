"""Plain-text extraction from resume files. Pure functions over bytes; never touches disk."""

import io
import re
import zipfile

MAX_PAGES = 15
MAX_CHARS = 60_000


class ExtractionError(Exception):
    pass


def extract_text(data: bytes, mime: str) -> str:
    if mime == "application/pdf":
        text = _pdf(data)
    else:
        text = _docx(data)
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 40:
        raise ExtractionError(
            "No readable text found. Scanned resumes need a text-based PDF or DOCX."
        )
    return text[:MAX_CHARS]


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("Password-protected PDFs are not supported")
        return "\n".join((page.extract_text() or "") for page in reader.pages[:MAX_PAGES])
    except ExtractionError:
        raise
    except (PdfReadError, ValueError, KeyError) as e:
        raise ExtractionError("This PDF could not be read") from e
    except Exception as e:  # malformed untrusted input can trip any parser internals
        raise ExtractionError("This PDF could not be read") from e


def _docx(data: bytes) -> str:
    import docx

    try:
        doc = docx.Document(io.BytesIO(data))
    except (zipfile.BadZipFile, KeyError, ValueError) as e:
        raise ExtractionError("This Word document could not be read") from e
    except Exception as e:  # malformed untrusted input can trip any parser internals
        raise ExtractionError("This Word document could not be read") from e
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(parts)
