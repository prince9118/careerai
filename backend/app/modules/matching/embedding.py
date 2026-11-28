"""Embedding generation and storage (embedding service + its background tasks)."""

import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.embeddings import LOCAL_MODEL, local_embedding
from app.ai.llm import LLMError, get_llm
from app.ai.service import record_run
from app.core.config import settings
from app.core.db import SessionLocal, set_rls
from app.core.enums import ConsentType
from app.core.tasks import task
from app.modules.candidates.models import (
    CandidateExperience,
    CandidatePreferences,
    CandidateProfile,
    CandidateSkill,
)
from app.modules.jobs.models import Job, JobSkill
from app.modules.matching.features import candidate_texts, job_texts
from app.modules.matching.models import CandidateEmbedding, JobEmbedding
from app.modules.skills.models import Skill


def active_model(allow_provider: bool = True) -> str:
    return (
        settings.openai_embedding_model if allow_provider and get_llm() is not None else LOCAL_MODEL
    )


async def embed(
    db: AsyncSession, texts: list[str], *, allow_provider: bool = True
) -> tuple[list[list[float]], str]:
    """Vectors and the model that produced them; falls back to local on provider failure."""
    llm = get_llm() if allow_provider else None
    if llm is not None:
        try:
            vecs = await llm.embed(texts)
            model = (
                settings.openai_embedding_model
                if llm.provider == "openai"
                else f"{llm.provider}-embed"
            )
            if llm.provider == "fake":
                model = LOCAL_MODEL  # FakeLLM embeds locally; keep vectors comparable in tests
            return vecs, model
        except LLMError as e:
            await record_run(db, task="embed", provider=llm.provider, status="error", error=str(e))
    return [local_embedding(t) for t in texts], LOCAL_MODEL


def _hash(model: str, *texts: str) -> str:
    return hashlib.sha256((model + "\x00" + "\x00".join(texts)).encode()).hexdigest()


async def refresh_candidate(
    db: AsyncSession, candidate_id: uuid.UUID, *, allow_provider: bool
) -> bool:
    """(Re)embed a candidate if their text changed. Returns True when vectors were written."""
    profile = await db.get(CandidateProfile, candidate_id)
    if profile is None:
        return False
    exps = (
        await db.scalars(
            select(CandidateExperience)
            .where(CandidateExperience.candidate_id == candidate_id)
            .order_by(CandidateExperience.is_current.desc(), CandidateExperience.start_date.desc())
        )
    ).all()
    skills = list(
        (
            await db.scalars(
                select(Skill.name)
                .join(CandidateSkill, CandidateSkill.skill_id == Skill.id)
                .where(CandidateSkill.candidate_id == candidate_id)
                .order_by(Skill.name)
            )
        ).all()
    )
    prefs = await db.get(CandidatePreferences, candidate_id)
    profile_text, titles_text = candidate_texts(
        profile,
        [e.title for e in exps],
        [e.description or "" for e in exps],
        skills,
        list(prefs.desired_titles or []) if prefs else [],
    )
    if not profile_text:
        return False
    model = active_model(allow_provider)
    h = _hash(model, profile_text, titles_text)
    current = await db.get(CandidateEmbedding, (candidate_id, "profile"))
    if current is not None and current.content_hash == h:
        return False
    vecs, model = await embed(
        db, [profile_text, titles_text or profile_text], allow_provider=allow_provider
    )
    for kind, vec in zip(("profile", "titles"), vecs, strict=True):
        await db.execute(
            insert(CandidateEmbedding)
            .values(
                candidate_id=candidate_id, kind=kind, model=model, content_hash=h, embedding=vec
            )
            .on_conflict_do_update(
                index_elements=["candidate_id", "kind"],
                set_={"model": model, "content_hash": h, "embedding": vec},
            )
        )
    return True


async def refresh_job(db: AsyncSession, job_id: uuid.UUID) -> bool:
    job = await db.get(Job, job_id)
    if job is None:
        return False
    rows = (
        await db.execute(
            select(Skill.name, JobSkill.importance)
            .join(JobSkill, JobSkill.skill_id == Skill.id)
            .where(JobSkill.job_id == job_id)
            .order_by(Skill.name)
        )
    ).all()
    required = [n for n, imp in rows if imp.value == "required"]
    preferred = [n for n, imp in rows if imp.value == "preferred"]
    profile_text, titles_text = job_texts(job, required, preferred)
    model = active_model()
    h = _hash(model, profile_text, titles_text)
    current = await db.get(JobEmbedding, (job_id, "profile"))
    if current is not None and current.content_hash == h:
        return False
    vecs, model = await embed(db, [profile_text, titles_text])
    for kind, vec in zip(("profile", "titles"), vecs, strict=True):
        await db.execute(
            insert(JobEmbedding)
            .values(
                job_id=job_id,
                kind=kind,
                company_id=job.company_id,
                model=model,
                content_hash=h,
                embedding=vec,
            )
            .on_conflict_do_update(
                index_elements=["job_id", "kind"],
                set_={"model": model, "content_hash": h, "embedding": vec},
            )
        )
    return True


def _uuid(v: uuid.UUID | str) -> uuid.UUID:
    return v if isinstance(v, uuid.UUID) else uuid.UUID(str(v))


@task("embed_candidate")
async def embed_candidate_task(candidate_id: uuid.UUID | str, user_id: uuid.UUID | str) -> None:
    from app.modules.candidates.service import has_consent

    cid, uid = _uuid(candidate_id), _uuid(user_id)
    async with SessionLocal() as db:
        await set_rls(db, user_id=uid, candidate_id=cid)
        # Candidate text reaches the provider only with AI-processing consent.
        allow = await has_consent(db, uid, ConsentType.ai_processing)
        if await refresh_candidate(db, cid, allow_provider=allow):
            await db.commit()


@task("embed_job")
async def embed_job_task(job_id: uuid.UUID | str, company_id: uuid.UUID | str) -> None:
    jid, coid = _uuid(job_id), _uuid(company_id)
    async with SessionLocal() as db:
        await set_rls(db, company_id=coid)
        if await refresh_job(db, jid):
            await db.commit()
