"""Retrieval + ranking for both directions, talent search, skill-gap analysis."""

import uuid
from collections import defaultdict
from datetime import date

from sqlalchemy import any_, func, insert, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import RequestContext
from app.core.enums import JobStatus
from app.core.errors import not_found
from app.modules.candidates.models import (
    CandidateEducation,
    CandidateExperience,
    CandidatePreferences,
    CandidateProfile,
    CandidateSkill,
)
from app.modules.jobs import service as jobs_service
from app.modules.jobs.models import Job, JobSkill
from app.modules.matching import engine
from app.modules.matching.embedding import embed_spaces
from app.modules.matching.engine import CandidateFeatures, JobFeatures, Match
from app.modules.matching.features import load_candidates, load_jobs
from app.modules.matching.models import (
    CandidateEmbedding,
    JobEmbedding,
    JobInteraction,
    RecommendationLog,
)
from app.modules.matching.schemas import (
    CandidateEducationView,
    CandidateMatch,
    CandidateSkillView,
    CandidateView,
    MatchOut,
    MatchSummary,
    RecentRole,
    Recommendation,
    SkillGap,
    SkillGapReport,
    TalentCard,
    TalentSearchIn,
    UnlockedJob,
)
from app.modules.skills import service as skills_service
from app.modules.skills.models import Skill

RETRIEVE_K = 200


def match_out(m: Match) -> MatchOut:
    return MatchOut(
        score=m.score,
        band=m.band,
        direction=m.direction,
        ranking_version=m.ranking_version,
        gated=m.gated,
        components=m.components,
        highlights=m.highlights,
        gaps=m.gaps,
        rerank=m.rerank,
        detail=m.detail,
        gated_reason=m.gated_reason,
    )


async def _log(
    db: AsyncSession,
    direction: str,
    subject: uuid.UUID,
    ranked: list[tuple[uuid.UUID, Match]],
    company_id: uuid.UUID | None = None,
) -> None:
    if not ranked:
        return
    # One multi-row VALUES statement: an executemany would add RETURNING, which needs SELECT
    # (the app role is insert-only on this table).
    rows = [
        {
            "direction": direction,
            "subject_id": subject,
            "item_id": item,
            "company_id": company_id,
            "rank": i + 1,
            "score": m.score,
            "ranking_version": m.ranking_version,
            "components": {k: v.get("score") for k, v in m.components.items()},
        }
        for i, (item, m) in enumerate(ranked)
    ]
    await db.execute(insert(RecommendationLog.__table__).values(rows))  # type: ignore[arg-type]


# ------------------------------------------------------------------ candidate -> jobs


async def _candidate_job_pool(db: AsyncSession, c: CandidateFeatures) -> list[uuid.UUID]:
    ids: list[uuid.UUID] = []
    if c.profile_vec is not None:
        ids += (
            await db.scalars(
                select(JobEmbedding.job_id)
                .join(Job, Job.id == JobEmbedding.job_id)
                .where(
                    JobEmbedding.kind == "profile",
                    JobEmbedding.model == c.embedding_model,
                    Job.status == JobStatus.published,
                )
                .order_by(JobEmbedding.embedding.cosine_distance(c.profile_vec))
                .limit(RETRIEVE_K)
            )
        ).all()
    if c.skills:
        ids += (
            await db.scalars(
                select(JobSkill.job_id)
                .join(Job, Job.id == JobSkill.job_id)
                .where(JobSkill.skill_id.in_(list(c.skills)), Job.status == JobStatus.published)
                .group_by(JobSkill.job_id)
                .order_by(func.count().desc())
                .limit(RETRIEVE_K)
            )
        ).all()
    ids += (
        await db.scalars(
            select(Job.id)
            .where(Job.status == JobStatus.published)
            .order_by(Job.published_at.desc())
            .limit(100)
        )
    ).all()
    return list(dict.fromkeys(ids))


async def ai_consents(db: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, bool]:
    """AI-processing consent per candidate, answered by Postgres for any context."""
    if not ids:
        return {}
    rows = await db.execute(
        select(CandidateProfile.id, func.cp_candidate_ai_ok(CandidateProfile.id)).where(
            CandidateProfile.id.in_(ids)
        )
    )
    return {cid: bool(ok) for cid, ok in rows.all()}


async def own_features(db: AsyncSession, ctx: RequestContext) -> CandidateFeatures:
    assert ctx.candidate_id is not None
    feats = await load_candidates(db, [ctx.candidate_id], own=True)
    return feats[ctx.candidate_id]


async def recommend_jobs(
    db: AsyncSession, ctx: RequestContext, limit: int = 20, *, rerank: bool = False
) -> list[Recommendation]:
    assert ctx.candidate_id is not None
    c = await own_features(db, ctx)
    jobs = await load_jobs(db, await _candidate_job_pool(db, c))
    scored = [(jid, engine.score(c, j, "candidate_to_job")) for jid, j in jobs.items()]
    ranked = sorted((x for x in scored if x[1].gated is None), key=lambda x: -x[1].score)
    if rerank:
        from app.ai.copilot import candidate_ai_ok
        from app.modules.matching import rerank as rr

        # The candidate's own features are the anchor: they reach the provider only with
        # their AI-processing consent. Job facts are public.
        if await candidate_ai_ok(db, ctx.candidate_id):
            ranked, _ = await rr.rerank(
                db,
                direction="candidate_to_job",
                anchor=rr.candidate_facts(c, include_salary=True),
                options=[(jid, m, rr.job_facts(jobs[jid]), True) for jid, m in ranked],
                user_id=ctx.user_id,
                company_id=None,
                subject=("candidate", ctx.candidate_id),
            )
    ranked = ranked[:limit]
    cards = {
        card.id: card
        for card in await jobs_service.cards_for(db, [jid for jid, _ in ranked], ctx.candidate_id)
    }
    await _log(db, "candidate_to_job", ctx.candidate_id, ranked)
    await db.commit()
    return [Recommendation(job=cards[jid], match=match_out(m)) for jid, m in ranked if jid in cards]


async def set_aside_jobs(
    db: AsyncSession, ctx: RequestContext, limit: int = 50
) -> list[Recommendation]:
    """Jobs that would have matched but break one of the candidate's dealbreakers, each with
    the rule it broke. Ranked by the score they would have had."""
    assert ctx.candidate_id is not None
    c = await own_features(db, ctx)
    jobs = await load_jobs(db, await _candidate_job_pool(db, c))
    ruled = [
        (jid, m)
        for jid, m in ((jid, engine.score(c, j, "candidate_to_job")) for jid, j in jobs.items())
        if m.gated and m.gated.startswith("dealbreaker:")
    ]
    ruled.sort(key=lambda x: -engine.ungated_total(x[1]))
    ruled = ruled[:limit]
    cards = {
        card.id: card
        for card in await jobs_service.cards_for(db, [jid for jid, _ in ruled], ctx.candidate_id)
    }
    return [Recommendation(job=cards[jid], match=match_out(m)) for jid, m in ruled if jid in cards]


async def match_for_job(db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID) -> MatchOut:
    c = await own_features(db, ctx)
    jobs = await load_jobs(db, [job_id])
    if job_id not in jobs or not jobs[job_id].published:
        raise not_found("Job")
    return match_out(engine.score(c, jobs[job_id], "candidate_to_job"))


async def dismiss(db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID) -> None:
    assert ctx.candidate_id is not None
    if await db.get(JobInteraction, (ctx.candidate_id, job_id, "dismiss")) is None:
        db.add(JobInteraction(candidate_id=ctx.candidate_id, job_id=job_id, kind="dismiss"))
        await db.commit()


async def undismiss(db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID) -> None:
    row = await db.get(JobInteraction, (ctx.candidate_id, job_id, "dismiss"))
    if row is not None:
        await db.delete(row)
        await db.commit()


async def skill_gap(
    db: AsyncSession, ctx: RequestContext, job_id: uuid.UUID | None, target_title: str | None
) -> SkillGapReport:
    c = await own_features(db, ctx)
    if job_id:
        pool, scope = [job_id], "job"
    elif target_title:
        like = f"%{target_title.strip()}%"
        pool = list(
            (
                await db.scalars(
                    select(Job.id)
                    .where(Job.status == JobStatus.published, Job.title.ilike(like))
                    .limit(50)
                )
            ).all()
        )
        scope = f"title:{target_title.strip()}"
    else:
        pool, scope = await _candidate_job_pool(db, c), "recommendations"
    jobs = await load_jobs(db, pool)
    base = {jid: engine.score(c, j, "candidate_to_job") for jid, j in jobs.items()}
    considered = sorted(
        (jid for jid, m in base.items() if m.gated is None or job_id),
        key=lambda jid: -base[jid].score,
    )[:20]

    freq: dict[int, float] = defaultdict(float)
    importance: dict[int, str] = {}
    refs: dict[int, engine.SkillRef] = {}
    for jid in considered:
        for r in jobs[jid].requirements:
            if r.skill.id in c.skills:
                continue
            freq[r.skill.id] += 1.0 if r.importance == "required" else 0.5
            if importance.get(r.skill.id) != "required":
                importance[r.skill.id] = r.importance
            refs[r.skill.id] = r.skill

    gaps: list[SkillGap] = []
    for sid in sorted(freq, key=lambda s: -freq[s])[:8]:
        boosted = engine.with_extra_skill(c, refs[sid])
        unlocked: list[UnlockedJob] = []
        for jid in considered:
            before = base[jid].score
            after = engine.score(boosted, jobs[jid], "candidate_to_job").score
            if after - before >= 0.02:
                unlocked.append(
                    UnlockedJob(
                        job_id=jid, title=jobs[jid].title, score_before=before, score_after=after
                    )
                )
        unlocked.sort(key=lambda u: -(u.score_after - u.score_before))
        gaps.append(
            SkillGap(
                skill=refs[sid].name,
                importance=importance[sid],
                frequency=freq[sid],
                jobs_unlocked=unlocked[:5],
            )
        )
    return SkillGapReport(scope=scope, jobs_considered=len(considered), gaps=gaps)


# ------------------------------------------------------------------ company -> candidates


async def _talent_cards(db: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, TalentCard]:
    """Anonymised cards. RLS returns only candidates this company may see."""
    if not ids:
        return {}
    profiles = {
        p.id: p
        for p in (
            await db.scalars(select(CandidateProfile).where(CandidateProfile.id.in_(ids)))
        ).all()
    }
    prefs = {
        p.candidate_id: p
        for p in (
            await db.scalars(
                select(CandidatePreferences).where(CandidatePreferences.candidate_id.in_(profiles))
            )
        ).all()
    }
    roles: dict[uuid.UUID, list[RecentRole]] = defaultdict(list)
    today = date.today()
    for e in (
        await db.scalars(
            select(CandidateExperience)
            .where(CandidateExperience.candidate_id.in_(profiles))
            .order_by(CandidateExperience.is_current.desc(), CandidateExperience.start_date.desc())
        )
    ).all():
        if len(roles[e.candidate_id]) < 3:
            years = round(((e.end_date or today) - e.start_date).days / 365.25, 1)
            roles[e.candidate_id].append(
                RecentRole(title=e.title, industry=e.company_industry, years=years)
            )
    top: dict[uuid.UUID, list[str]] = defaultdict(list)
    for cid, name in (
        await db.execute(
            select(CandidateSkill.candidate_id, Skill.name)
            .join(Skill, Skill.id == CandidateSkill.skill_id)
            .where(CandidateSkill.candidate_id.in_(profiles))
            .order_by(CandidateSkill.years.desc().nulls_last(), Skill.name)
        )
    ).all():
        if len(top[cid]) < 8:
            top[cid].append(name)
    out = {}
    for cid, p in profiles.items():
        pr = prefs.get(cid)
        title = (
            roles[cid][0].title
            if roles.get(cid)
            else (pr.desired_titles[0] if pr and pr.desired_titles else None)
        )
        out[cid] = TalentCard(
            candidate_id=cid,
            title=title,
            seniority=p.seniority,
            total_years=float(p.total_years_experience or 0),
            top_skills=top.get(cid, []),
            country=p.location_country,
            work_modes=list(pr.work_modes or []) if pr else [],
            job_search_status=p.job_search_status,
            recent_roles=roles.get(cid, []),
        )
    return out


async def _candidate_pool_for_job(db: AsyncSession, j: JobFeatures) -> list[uuid.UUID]:
    ids: list[uuid.UUID] = []
    # One nearest-neighbour search per embedding space, so candidates embedded locally (no AI
    # consent) are found as well as those embedded by the provider.
    spaces = {m: v[0] for m, v in j.vectors.items() if v[0] is not None} or (
        {j.embedding_model: j.profile_vec}
        if j.profile_vec is not None and j.embedding_model
        else {}
    )
    for model, vec in spaces.items():
        ids += (
            await db.scalars(
                select(CandidateEmbedding.candidate_id)
                .where(CandidateEmbedding.kind == "profile", CandidateEmbedding.model == model)
                .order_by(CandidateEmbedding.embedding.cosine_distance(vec))
                .limit(RETRIEVE_K)
            )
        ).all()
    skill_ids = [r.skill.id for r in j.requirements]
    if skill_ids:
        ids += (
            await db.scalars(
                select(CandidateSkill.candidate_id)
                .where(CandidateSkill.skill_id.in_(skill_ids))
                .group_by(CandidateSkill.candidate_id)
                .order_by(func.count().desc())
                .limit(RETRIEVE_K)
            )
        ).all()
    ids += (
        await db.scalars(
            select(CandidateProfile.id).order_by(CandidateProfile.updated_at.desc()).limit(100)
        )
    ).all()
    return list(dict.fromkeys(ids))


async def recommend_candidates(
    db: AsyncSession,
    ctx: RequestContext,
    job_id: uuid.UUID,
    limit: int = 20,
    *,
    rerank: bool = False,
) -> list[CandidateMatch]:
    job = await db.scalar(select(Job).where(Job.id == job_id, Job.company_id == ctx.company_id))
    if job is None:
        raise not_found("Job")
    j = (await load_jobs(db, [job_id]))[job_id]
    j.published = True  # recruiters may preview matches for drafts
    cands = await load_candidates(db, await _candidate_pool_for_job(db, j))
    scored = [(cid, engine.score(c, j, "company_to_candidate")) for cid, c in cands.items()]
    ranked = sorted((x for x in scored if x[1].gated is None), key=lambda x: -x[1].score)
    if rerank:
        from app.modules.matching import rerank as rr

        head = ranked[: rr.RERANK_N]
        ok = await ai_consents(db, [cid for cid, _ in head])
        ranked, _ = await rr.rerank(
            db,
            direction="company_to_candidate",
            anchor=rr.job_facts(j),
            options=[
                (cid, m, rr.candidate_facts(cands[cid], include_salary=False), ok.get(cid, False))
                for cid, m in ranked
            ],
            user_id=ctx.user_id,
            company_id=ctx.company_id,
            subject=("job", job_id),
        )
    ranked = ranked[:limit]
    cards = await _talent_cards(db, [cid for cid, _ in ranked])
    await _log(db, "company_to_candidate", job_id, ranked, ctx.company_id)
    await db.commit()
    return [
        CandidateMatch(candidate=cards[cid], match=match_out(m))
        for cid, m in ranked
        if cid in cards
    ]


async def talent_search(
    db: AsyncSession, ctx: RequestContext, q: TalentSearchIn
) -> list[TalentCard]:
    if q.job_id:
        matches = await recommend_candidates(db, ctx, q.job_id, q.limit * 2)
        pool_cards = [
            m.candidate.model_copy(
                update={
                    "match": MatchSummary(
                        score=m.match.score, band=m.match.band, highlights=m.match.highlights
                    )
                }
            )
            for m in matches
        ]
        return [c for c in pool_cards if _passes(c, q)][: q.limit]

    stmt = select(CandidateProfile.id)
    if q.seniority:
        stmt = stmt.where(CandidateProfile.seniority == q.seniority)
    if q.min_years is not None:
        stmt = stmt.where(CandidateProfile.total_years_experience >= q.min_years)
    if q.country:
        stmt = stmt.where(func.upper(CandidateProfile.location_country) == q.country.upper())
    if q.skills:
        resolved = await skills_service.resolve(db, q.skills, create=False)
        wanted = {s.id for s in resolved.values()}
        if len(wanted) < len({skills_service.key(s) for s in q.skills}):
            return []  # an unknown skill can't be matched by anyone
        stmt = stmt.where(
            CandidateProfile.id.in_(
                select(CandidateSkill.candidate_id)
                .where(CandidateSkill.skill_id.in_(wanted))
                .group_by(CandidateSkill.candidate_id)
                .having(func.count() == len(wanted))
            )
        )
    if q.work_mode:
        stmt = stmt.where(
            CandidateProfile.id.in_(
                select(CandidatePreferences.candidate_id).where(
                    or_(
                        literal(q.work_mode.value) == any_(CandidatePreferences.work_modes),
                        func.cardinality(CandidatePreferences.work_modes) == 0,
                    )
                )
            )
        )
    sims: dict[uuid.UUID, float] = {}  # already rescaled to 0..1 per embedding space
    if q.query and q.query.strip():
        for model, vec in (await embed_spaces(db, q.query.strip())).items():
            lo, hi = engine.SEMANTIC_RANGE.get(model, engine.DEFAULT_SEMANTIC_RANGE)
            rows = (
                await db.execute(
                    select(
                        CandidateEmbedding.candidate_id,
                        CandidateEmbedding.embedding.cosine_distance(vec),
                    )
                    .where(
                        CandidateEmbedding.kind == "profile",
                        CandidateEmbedding.model == model,
                        CandidateEmbedding.candidate_id.in_(stmt),
                    )
                    .order_by(CandidateEmbedding.embedding.cosine_distance(vec))
                    .limit(q.limit)
                )
            ).all()
            for cid, dist in rows:
                sims[cid] = max(0.0, min(1.0, (1 - float(dist) - lo) / (hi - lo)))
        ids = sorted(sims, key=lambda cid: -sims[cid])[: q.limit]
    else:
        ids = list(
            (
                await db.scalars(
                    stmt.order_by(CandidateProfile.total_years_experience.desc()).limit(q.limit)
                )
            ).all()
        )
    cards = await _talent_cards(db, ids)
    out = []
    for cid in ids:
        if cid not in cards:
            continue
        card = cards[cid]
        if cid in sims:
            s = round(sims[cid], 4)
            card = card.model_copy(
                update={"match": MatchSummary(score=s, band=engine.band(s), highlights=[])}
            )
        out.append(card)
    return out


def _passes(card: TalentCard, q: TalentSearchIn) -> bool:
    if q.seniority and card.seniority != q.seniority:
        return False
    if q.min_years is not None and card.total_years < q.min_years:
        return False
    if q.country and (card.country or "").upper() != q.country.upper():
        return False
    return not (q.work_mode and card.work_modes and q.work_mode.value not in card.work_modes)


async def candidate_view(
    db: AsyncSession, ctx: RequestContext, candidate_id: uuid.UUID
) -> CandidateView:
    cards = await _talent_cards(db, [candidate_id])
    if candidate_id not in cards:
        raise not_found("Candidate")
    skills = (
        await db.execute(
            select(Skill.name, CandidateSkill.years)
            .join(CandidateSkill, CandidateSkill.skill_id == Skill.id)
            .where(CandidateSkill.candidate_id == candidate_id)
            .order_by(CandidateSkill.years.desc().nulls_last(), Skill.name)
        )
    ).all()
    edu = (
        await db.execute(
            select(CandidateEducation.degree, CandidateEducation.field_of_study).where(
                CandidateEducation.candidate_id == candidate_id
            )
        )
    ).all()
    view = CandidateView(
        **cards[candidate_id].model_dump(),
        skills=[
            CandidateSkillView(name=n, years=float(y) if y is not None else None) for n, y in skills
        ],
        education=[CandidateEducationView(degree=d, field_of_study=f) for d, f in edu if d or f],
    )
    return await _with_full_profile(db, ctx, candidate_id, view)


async def _with_full_profile(
    db: AsyncSession, ctx: RequestContext, candidate_id: uuid.UUID, view: CandidateView
) -> CandidateView:
    from app.modules.applications.models import Application
    from app.modules.applications.service import has_active_grant
    from app.modules.audit import service as audit
    from app.modules.candidates.models import Resume
    from app.modules.identity.models import User
    from app.modules.matching.schemas import (
        CompanyApplicationRef,
        FullEducation,
        FullExperience,
        FullProfile,
        ResumeRef,
    )

    assert ctx.company_id is not None
    apps = (
        await db.execute(
            select(Application.id, Application.job_id, Job.title, Application.stage)
            .join(Job, Job.id == Application.job_id)
            .where(
                Application.company_id == ctx.company_id, Application.candidate_id == candidate_id
            )
        )
    ).all()
    view.applications = [
        CompanyApplicationRef(application_id=a, job_id=j, job_title=t, stage=s.value)
        for a, j, t, s in apps
    ]
    if not await has_active_grant(db, ctx.company_id, candidate_id):
        return view
    p = await db.get(CandidateProfile, candidate_id)
    assert p is not None
    user = await db.get(User, p.user_id)
    exps = (
        await db.scalars(
            select(CandidateExperience)
            .where(CandidateExperience.candidate_id == candidate_id)
            .order_by(CandidateExperience.is_current.desc(), CandidateExperience.start_date.desc())
        )
    ).all()
    edus = (
        await db.scalars(
            select(CandidateEducation).where(CandidateEducation.candidate_id == candidate_id)
        )
    ).all()
    resumes = (
        await db.scalars(
            select(Resume).where(Resume.candidate_id == candidate_id, Resume.deleted_at.is_(None))
        )
    ).all()
    view.access = "full"
    view.full = FullProfile(
        full_name=user.full_name if user else "",
        email=user.email if user else "",
        phone=p.phone,
        links=p.links or [],
        location_city=p.location_city,
        headline=p.headline,
        summary=p.summary,
        experiences=[
            FullExperience(
                title=e.title,
                company_name=e.company_name,
                industry=e.company_industry,
                start_date=e.start_date.isoformat(),
                end_date=e.end_date.isoformat() if e.end_date else None,
                is_current=e.is_current,
                description=e.description,
            )
            for e in exps
        ],
        educations=[
            FullEducation(
                institution=e.institution, degree=e.degree, field_of_study=e.field_of_study
            )
            for e in edus
        ],
        resumes=[
            ResumeRef(id=r.id, filename=r.original_filename, is_primary=r.is_primary)
            for r in resumes
        ],
    )
    await audit.record(
        db, ctx, "candidate.profile_viewed", target_type="candidate", target_id=candidate_id
    )
    await db.commit()
    return view
