"""Skill normalisation: map free-text skill names onto the canonical taxonomy.

Order: exact name -> alias -> (Milestone 7) embedding nearest neighbour -> new unverified
skill. Normalisation is what makes "Postgres" match "PostgreSQL" in matching.
"""

import re
import unicodedata
from collections.abc import Iterable

from sqlalchemy import any_, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.modules.skills.data import SKILLS
from app.modules.skills.models import Skill

MAX_SKILL_LEN = 100


def clean(raw: str) -> str:
    s = unicodedata.normalize("NFKC", raw).strip()
    s = re.sub(r"\s+", " ", s)
    return s[:MAX_SKILL_LEN]


def key(raw: str) -> str:
    return clean(raw).lower()


def slugify(name: str) -> str:
    s = name.lower().replace("+", "plus").replace("#", "sharp").replace(".", "dot")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "skill"


def seed_skills(db: Session) -> int:
    """Idempotent upsert of the curated taxonomy (sync; used by the CLI and tests)."""
    for name, category, aliases, _ in SKILLS:
        db.execute(
            insert(Skill)
            .values(
                name=name,
                slug=slugify(name),
                category=category,
                aliases=[a.lower() for a in aliases],
                is_verified=True,
            )
            .on_conflict_do_update(
                index_elements=[Skill.name],
                set_={
                    "category": category,
                    "aliases": [a.lower() for a in aliases],
                    "is_verified": True,
                },
            )
        )
    ids = {name: sid for name, sid in db.execute(select(Skill.name, Skill.id)).all()}
    for name, _, _, parent in SKILLS:
        if parent:
            db.execute(
                Skill.__table__.update()  # type: ignore[attr-defined]
                .where(Skill.id == ids[name])
                .values(parent_id=ids[parent])
            )
    db.commit()
    return len(SKILLS)


async def search(db: AsyncSession, q: str, limit: int = 10) -> list[Skill]:
    k = key(q)
    if not k:
        return []
    like = f"%{k.replace('%', '').replace('_', '')}%"
    stmt = (
        select(Skill)
        .where(
            Skill.is_verified.is_(True),
            or_(func.lower(Skill.name).like(like), literal(k) == any_(Skill.aliases)),
        )
        .order_by(
            (func.lower(Skill.name) == k).desc(),
            func.lower(Skill.name).startswith(k).desc(),
            func.length(Skill.name),
        )
        .limit(limit)
    )
    return list((await db.scalars(stmt)).all())


async def resolve(db: AsyncSession, names: Iterable[str], create: bool = True) -> dict[str, Skill]:
    """Map raw names to canonical skills. Unknown names become unverified skills."""
    wanted = {key(n): clean(n) for n in names if clean(n)}
    if not wanted:
        return {}
    keys = list(wanted)
    rows = (
        await db.scalars(
            select(Skill).where(or_(func.lower(Skill.name).in_(keys), Skill.aliases.overlap(keys)))
        )
    ).all()
    found: dict[str, Skill] = {}
    for skill in rows:
        for k in [skill.name.lower(), *skill.aliases]:
            if k in wanted:
                # Prefer verified skills when a key is ambiguous.
                if k not in found or (skill.is_verified and not found[k].is_verified):
                    found[k] = skill
    missing = [k for k in keys if k not in found]
    if missing and create:
        for k in missing:
            name = wanted[k]
            await db.execute(
                insert(Skill)
                .values(
                    name=name,
                    slug=_unique_slug(name),
                    category="other",
                    aliases=[],
                    is_verified=False,
                )
                .on_conflict_do_nothing(index_elements=[Skill.name])
            )
        created = (await db.scalars(select(Skill).where(func.lower(Skill.name).in_(missing)))).all()
        for skill in created:
            found[skill.name.lower()] = skill
    return {wanted[k]: found[k] for k in keys if k in found}


def _unique_slug(name: str) -> str:
    # Unverified skills may collide on slug (e.g. "C++" vs "C plus plus"); suffix with a
    # short hash so the unique constraint never rejects user input.
    import hashlib

    return f"{slugify(name)[:80]}-{hashlib.sha256(name.lower().encode()).hexdigest()[:6]}"
