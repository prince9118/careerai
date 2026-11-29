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


def provider_model() -> str | None:
    """The provider's embedding model when one is configured, else None.
    (The test FakeLLM embeds locally, so it counts as no provider here.)"""
    llm = get_llm("embed")
    if llm is None or llm.provider == "fake":
        return None
    return settings.openai_embedding_model


def active_model(allow_provider: bool = True) -> str:
    return (provider_model() if allow_provider else None) or LOCAL_MODEL


async def _provider_vectors(db: AsyncSession, texts: list[str]) -> list[list[float]] | None:
    llm = get_llm("embed")
    if llm is None:
        return None
    try:
        return await llm.embed(texts)
    except LLMError as e:
        await record_run(db, task="embed", provider=llm.provider, status="error", error=str(e))
        return None


async def embed(
    db: AsyncSession, texts: list[str], *, allow_provider: bool = True
) -> tuple[list[list[float]], str]:
    """Vectors and the model that produced them; falls back to local on provider failure."""
    if allow_provider and provider_model() is not None:
        vecs = await _provider_vectors(db, texts)
        if vecs is not None:
            return vecs, active_model()
    return [local_embedding(t) for t in texts], LOCAL_MODEL


async def embed_spaces(db: AsyncSession, text: str) -> dict[str, list[float]]:
    """One query vector per embedding space in use: always local, plus the provider's.
    Lets a search reach candidates embedded locally (no AI consent) as well as the rest."""
    out = {LOCAL_MODEL: local_embedding(text)}
    if provider_model() is not None:
        vecs = await _provider_vectors(db, [text])
        if vecs is not None:
            out[active_model()] = vecs[0]
    return out


def _hash(model: str, *texts: str) -> str:
    return hashlib.sha256((model + "\x00" + "\x00".join(texts)).encode()).hexdigest()


async def refresh_candidate(
    db: AsyncSession, candidate_id: uuid.UUID, *, allow_provider: bool
) -> bool:
    """(Re)embed a candidate if their text or permitted model changed.
    Returns True when vectors were written."""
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
    texts = (profile_text, titles_text or profile_text)
    current = await db.get(CandidateEmbedding, (candidate_id, "profile"))
    # Skip only when the stored vector came from the model we would use now. A vector that
    # fell back to local (provider down, no credit) is retried; withdrawing consent moves the
    # candidate back to local vectors.
    if current is not None and current.content_hash == _hash(active_model(allow_provider), *texts):
        return False
    vecs, model = await embed(db, list(texts), allow_provider=allow_provider)
    h = _hash(model, *texts)
    if current is not None and current.content_hash == h:
        return False  # fell back again and nothing changed: keep what is stored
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
    """Embed a job in every space in use (local always, provider when configured).
    Job text is public, so no consent applies. Returns True when any vector was written."""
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
    texts = job_texts(job, required, preferred)
    wrote = False
    for model in [LOCAL_MODEL, *([m] if (m := provider_model()) else [])]:
        h = _hash(model, *texts)
        current = await db.get(JobEmbedding, (job_id, "profile", model))
        if current is not None and current.content_hash == h:
            continue
        vecs = (
            [local_embedding(t) for t in texts]
            if model == LOCAL_MODEL
            else await _provider_vectors(db, list(texts))
        )
        if vecs is None:
            continue  # provider unavailable: the local vector keeps the job matchable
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
                    index_elements=["job_id", "kind", "model"],
                    set_={"content_hash": h, "embedding": vec},
                )
            )
        wrote = True
    return wrote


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
