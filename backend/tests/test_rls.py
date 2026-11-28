"""Row-Level Security as the second line of defence.

These tests query the database as the app role with *no* application-level tenant filter
and assert that Postgres itself still isolates tenants.
"""

import uuid

import psycopg
import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import SessionLocal, set_rls
from app.modules.audit.models import AuditLog
from app.modules.candidates.models import CandidateProfile
from app.modules.companies.models import Company, CompanyInvitation, CompanyMember
from tests.conftest import API, OWNER_DSN, TEST_DB, Actors


async def _count(db: AsyncSession, model: type) -> int:
    return int(await db.scalar(select(func.count()).select_from(model)) or 0)


async def test_app_role_cannot_bypass_rls() -> None:
    async with SessionLocal() as db:
        row = (
            await db.execute(
                text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
            )
        ).one()
        assert row == (False, False)


async def test_no_context_sees_no_tenant_rows(actors: Actors) -> None:
    async with SessionLocal() as db:
        assert await _count(db, CompanyMember) == 0
        assert await _count(db, CompanyInvitation) == 0
        assert await _count(db, AuditLog) == 0
        assert await _count(db, CandidateProfile) == 0
        # Public company profiles stay readable.
        assert await _count(db, Company) == 2


async def test_tenant_context_sees_only_own_rows(actors: Actors) -> None:
    await actors.admin_a.post(f"{API}/company/invitations", json={"email": "a1@example.com"})
    await actors.admin_b.post(f"{API}/company/invitations", json={"email": "b1@example.com"})
    company_a = uuid.UUID(actors.company_a["id"])

    async with SessionLocal() as db:
        await set_rls(db, company_id=company_a)
        member_companies = set((await db.scalars(select(CompanyMember.company_id))).all())
        invite_emails = set((await db.scalars(select(CompanyInvitation.email))).all())
        audit_companies = set((await db.scalars(select(AuditLog.company_id))).all())
    with psycopg.connect(f"{OWNER_DSN}/{TEST_DB}") as conn:
        expected = {
            r[0]
            for r in conn.execute(
                "SELECT email FROM company_invitations WHERE company_id = %s", (company_a,)
            ).fetchall()
        }
    assert member_companies == {company_a}
    assert invite_emails == expected and "a1@example.com" in expected
    assert "b1@example.com" not in invite_emails
    assert audit_companies == {company_a}


async def test_cannot_write_into_another_tenant(actors: Actors) -> None:
    company_a = uuid.UUID(actors.company_a["id"])
    company_b = uuid.UUID(actors.company_b["id"])
    async with SessionLocal() as db:
        await set_rls(db, company_id=company_a)
        # UPDATE on B's rows silently matches nothing.
        result = await db.execute(
            update(CompanyMember).where(CompanyMember.company_id == company_b).values(role="admin")
        )
        assert result.rowcount == 0
        result = await db.execute(
            update(Company).where(Company.id == company_b).values(name="pwned")
        )
        assert result.rowcount == 0
        # INSERT of a row for B is rejected outright.
        db.add(
            CompanyMember(
                company_id=company_b,
                user_id=uuid.UUID(actors.recruiter_a_me["id"]),
                role="admin",
            )
        )
        with pytest.raises(Exception, match="row-level security"):
            await db.flush()


async def test_invitation_visible_only_with_its_token(actors: Actors) -> None:
    await actors.admin_a.post(f"{API}/company/invitations", json={"email": "tok@example.com"})
    with psycopg.connect(f"{OWNER_DSN}/{TEST_DB}") as conn:
        (token_hash,) = conn.execute(
            "SELECT token_hash FROM company_invitations WHERE email = 'tok@example.com'"
        ).fetchone()
    async with SessionLocal() as db:
        await set_rls(db, invite_token_hash="0" * 64)
        assert await _count(db, CompanyInvitation) == 0
    async with SessionLocal() as db:
        await set_rls(db, invite_token_hash=token_hash)
        assert await _count(db, CompanyInvitation) == 1


async def test_audit_log_is_append_only(actors: Actors) -> None:
    company_a = uuid.UUID(actors.company_a["id"])
    async with SessionLocal() as db:
        await set_rls(db, company_id=company_a)
        with pytest.raises(Exception, match="permission denied"):
            await db.execute(text("UPDATE audit_logs SET action = 'tampered'"))
    async with SessionLocal() as db:
        await set_rls(db, company_id=company_a)
        with pytest.raises(Exception, match="permission denied"):
            await db.execute(text("DELETE FROM audit_logs"))


async def test_candidate_profile_visible_only_to_owner(actors: Actors) -> None:
    me = (await actors.candidate.get(f"{API}/auth/me")).json()
    async with SessionLocal() as db:
        await set_rls(db, user_id=uuid.UUID(actors.recruiter_a_me["id"]))
        assert await _count(db, CandidateProfile) == 0
    async with SessionLocal() as db:
        await set_rls(db, user_id=uuid.UUID(me["id"]))
        assert await _count(db, CandidateProfile) == 1


async def test_context_survives_commit() -> None:
    """after_begin re-applies the context to each new transaction."""
    cid = uuid.uuid4()
    async with SessionLocal() as db:
        await set_rls(db, company_id=cid)
        await db.commit()
        value = await db.scalar(text("SELECT current_setting('app.company_id', true)"))
        assert value == str(cid)
