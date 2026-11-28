"""Background task handlers for the AI layer.

Handlers receive ids plus the tenant context of the request that enqueued them, and apply
that context to their own session, so they run under the same row-level security as the API.
"""

import logging
import uuid

from app.ai import service as ai
from app.ai.extract_text import ExtractionError, extract_text
from app.core.db import SessionLocal, set_rls
from app.core.enums import ConsentType, ResumeStatus
from app.core.tasks import task
from app.modules.candidates.models import Resume, ResumeFile

log = logging.getLogger(__name__)


def _uuid(v: uuid.UUID | str) -> uuid.UUID:
    return v if isinstance(v, uuid.UUID) else uuid.UUID(str(v))


@task("parse_resume")
async def parse_resume(
    resume_id: uuid.UUID | str, candidate_id: uuid.UUID | str, user_id: uuid.UUID | str
) -> None:
    from sqlalchemy import select

    from app.modules.candidates.service import has_consent

    rid, cid, uid = _uuid(resume_id), _uuid(candidate_id), _uuid(user_id)
    async with SessionLocal() as db:
        await set_rls(db, user_id=uid, candidate_id=cid)
        resume = await db.get(Resume, rid)
        if resume is None or resume.deleted_at is not None or resume.candidate_id != cid:
            return
        resume.status, resume.parse_error = ResumeStatus.processing, None
        await db.commit()

        data = await db.scalar(select(ResumeFile.data).where(ResumeFile.resume_id == rid))
        try:
            if data is None:
                raise ExtractionError("The resume file is missing")
            text = extract_text(data, resume.mime_type)
        except ExtractionError as e:
            resume.status, resume.parse_error = ResumeStatus.failed, str(e)[:500]
            await db.commit()
            return

        # Resume text only goes to the AI provider with explicit consent.
        allow_llm = await has_consent(db, uid, ConsentType.ai_processing)
        try:
            parsed, provider = await ai.parse_resume_text(
                db, text, allow_llm=allow_llm, user_id=uid, resume_id=rid
            )
        except Exception:
            log.exception("resume parsing failed", extra={"resume_id": str(rid)})
            await db.rollback()
            resume = await db.get(Resume, rid)
            if resume is not None:
                resume.status, resume.parse_error = (
                    ResumeStatus.failed,
                    "We couldn't read this resume",
                )
                await db.commit()
            return
        resume.extracted_text = text
        resume.parsed_data = {**parsed.model_dump(mode="json"), "_provider": provider}
        resume.status = ResumeStatus.parsed
        await db.commit()
