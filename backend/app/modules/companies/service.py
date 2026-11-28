import re
import unicodedata
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.context import RequestContext
from app.core.db import set_rls
from app.core.email import Email, EmailSender
from app.core.enums import AccountType, CompanyRole, MemberStatus
from app.core.errors import AppError, conflict, forbidden, not_found
from app.core.ids import uuid7
from app.core.security import generate_token, hash_token
from app.modules.audit import service as audit
from app.modules.companies.models import Company, CompanyInvitation, CompanyMember
from app.modules.companies.schemas import (
    CompanyIn,
    CompanyUpdate,
    InvitationPreview,
    MemberOut,
)
from app.modules.identity.models import User


def _now() -> datetime:
    return datetime.now(UTC)


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return (s or "company")[:60]


async def _unique_slug(db: AsyncSession, name: str) -> str:
    base = slugify(name)
    taken = set((await db.scalars(select(Company.slug).where(Company.slug.like(f"{base}%")))).all())
    if base not in taken:
        return base
    n = 2
    while f"{base}-{n}" in taken:
        n += 1
    return f"{base}-{n}"


def _dump(data: CompanyIn | CompanyUpdate) -> dict[str, object]:
    values = data.model_dump(exclude_unset=True)
    if values.get("website") is not None:
        values["website"] = str(values["website"])
    return values


# ---------------------------------------------------------------- company profile


async def create_company(db: AsyncSession, ctx: RequestContext, data: CompanyIn) -> Company:
    if ctx.account_type is not AccountType.company_member:
        raise forbidden("Only company accounts can create a company", code="company_only")
    if ctx.company_id is not None:
        raise conflict("already_in_company", "You already belong to a company")

    company = Company(
        id=uuid7(), slug=await _unique_slug(db, data.name), created_by=ctx.user_id, **_dump(data)
    )
    db.add(company)
    await db.flush()
    await set_rls(db, company_id=company.id)
    db.add(CompanyMember(company_id=company.id, user_id=ctx.user_id, role=CompanyRole.admin))
    ctx.company_id, ctx.company_role = company.id, CompanyRole.admin
    await audit.record(db, ctx, "company.created", target_type="company", target_id=company.id)
    await db.commit()
    return company


async def get_company(db: AsyncSession, ctx: RequestContext) -> Company:
    company = await db.get(Company, ctx.company_id)
    if company is None:
        raise not_found("Company")
    return company


async def update_company(db: AsyncSession, ctx: RequestContext, data: CompanyUpdate) -> Company:
    company = await get_company(db, ctx)
    values = _dump(data)
    if "name" in values and values["name"] is None:
        raise AppError(422, "validation_error", "Company name cannot be empty")
    for key, value in values.items():
        setattr(company, key, value)
    await audit.record(
        db,
        ctx,
        "company.updated",
        target_type="company",
        target_id=company.id,
        metadata={"fields": sorted(values)},
    )
    await db.commit()
    await db.refresh(company)
    return company


async def get_public_company(db: AsyncSession, slug: str) -> Company:
    company = await db.scalar(select(Company).where(Company.slug == slug))
    if company is None:
        raise not_found("Company")
    return company


# ---------------------------------------------------------------- members


async def list_members(db: AsyncSession, ctx: RequestContext) -> list[MemberOut]:
    rows = await db.execute(
        select(CompanyMember, User)
        .join(User, User.id == CompanyMember.user_id)
        .where(
            CompanyMember.company_id == ctx.company_id, CompanyMember.status == MemberStatus.active
        )
        .order_by(CompanyMember.joined_at)
    )
    return [
        MemberOut(
            user_id=u.id, full_name=u.full_name, email=u.email, role=m.role, joined_at=m.joined_at
        )
        for m, u in rows.all()
    ]


async def _get_active_member(
    db: AsyncSession, ctx: RequestContext, user_id: uuid.UUID
) -> CompanyMember:
    member = await db.scalar(
        select(CompanyMember)
        .where(
            CompanyMember.company_id == ctx.company_id,
            CompanyMember.user_id == user_id,
            CompanyMember.status == MemberStatus.active,
        )
        .with_for_update()
    )
    if member is None:
        raise not_found("Member")
    return member


async def _assert_not_last_admin(
    db: AsyncSession, ctx: RequestContext, member: CompanyMember
) -> None:
    if member.role is not CompanyRole.admin:
        return
    # Lock all admin rows so two concurrent demotions cannot both pass the check.
    admins = (
        await db.scalars(
            select(CompanyMember.id)
            .where(
                CompanyMember.company_id == ctx.company_id,
                CompanyMember.role == CompanyRole.admin,
                CompanyMember.status == MemberStatus.active,
            )
            .with_for_update()
        )
    ).all()
    if len(admins) <= 1:
        raise conflict("last_admin", "A company must keep at least one admin")


async def update_member_role(
    db: AsyncSession, ctx: RequestContext, user_id: uuid.UUID, role: CompanyRole
) -> MemberOut:
    member = await _get_active_member(db, ctx, user_id)
    if member.role is not role:
        if role is not CompanyRole.admin:
            await _assert_not_last_admin(db, ctx, member)
        old = member.role
        member.role = role
        await audit.record(
            db,
            ctx,
            "member.role_changed",
            target_type="user",
            target_id=user_id,
            metadata={"from": old.value, "to": role.value},
        )
        await db.commit()
    user = await db.get(User, user_id)
    assert user is not None
    return MemberOut(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=member.role,
        joined_at=member.joined_at,
    )


async def remove_member(db: AsyncSession, ctx: RequestContext, user_id: uuid.UUID) -> None:
    member = await _get_active_member(db, ctx, user_id)
    await _assert_not_last_admin(db, ctx, member)
    member.status = MemberStatus.removed
    await audit.record(db, ctx, "member.removed", target_type="user", target_id=user_id)
    await db.commit()


# ---------------------------------------------------------------- invitations


def _pending_invitations(company_id: uuid.UUID):
    return select(CompanyInvitation).where(
        CompanyInvitation.company_id == company_id,
        CompanyInvitation.accepted_at.is_(None),
        CompanyInvitation.revoked_at.is_(None),
        CompanyInvitation.expires_at > func.now(),
    )


async def list_invitations(db: AsyncSession, ctx: RequestContext) -> list[CompanyInvitation]:
    assert ctx.company_id is not None
    stmt = _pending_invitations(ctx.company_id).order_by(CompanyInvitation.created_at.desc())
    return list((await db.scalars(stmt)).all())


async def create_invitation(
    db: AsyncSession, ctx: RequestContext, email: str, role: CompanyRole, mailer: EmailSender
) -> CompanyInvitation:
    assert ctx.company_id is not None
    existing_member = await db.scalar(
        select(CompanyMember.id)
        .join(User, User.id == CompanyMember.user_id)
        .where(
            CompanyMember.company_id == ctx.company_id,
            CompanyMember.status == MemberStatus.active,
            User.email == email,
        )
    )
    if existing_member is not None:
        raise conflict("already_member", "This person is already a member of your company")

    # Re-inviting replaces any pending invitation for the same email.
    await db.execute(
        update(CompanyInvitation)
        .where(
            CompanyInvitation.company_id == ctx.company_id,
            CompanyInvitation.email == email,
            CompanyInvitation.accepted_at.is_(None),
            CompanyInvitation.revoked_at.is_(None),
        )
        .values(revoked_at=_now())
    )
    token = generate_token()
    invitation = CompanyInvitation(
        id=uuid7(),
        company_id=ctx.company_id,
        email=email,
        role=role,
        token_hash=hash_token(token),
        invited_by=ctx.user_id,
        expires_at=_now() + timedelta(days=settings.invitation_ttl_days),
    )
    db.add(invitation)
    await audit.record(
        db,
        ctx,
        "member.invited",
        target_type="invitation",
        target_id=invitation.id,
        metadata={"email": email, "role": role.value},
    )
    company = await get_company(db, ctx)
    await db.commit()
    await db.refresh(invitation)

    await mailer.send(
        Email(
            to=email,
            subject=f"You're invited to join {company.name} on CareerPilot",
            text=f"{ctx.user.full_name} invited you to join {company.name} as {role.value}.\n\n"
            f"Accept the invitation (valid {settings.invitation_ttl_days} days):\n"
            f"{settings.frontend_url}/invite/{token}\n",
        )
    )
    return invitation


async def revoke_invitation(
    db: AsyncSession, ctx: RequestContext, invitation_id: uuid.UUID
) -> None:
    assert ctx.company_id is not None
    invitation = await db.scalar(
        _pending_invitations(ctx.company_id).where(CompanyInvitation.id == invitation_id)
    )
    if invitation is None:
        raise not_found("Invitation")
    invitation.revoked_at = _now()
    await audit.record(
        db, ctx, "member.invitation_revoked", target_type="invitation", target_id=invitation_id
    )
    await db.commit()


async def _load_invitation_by_token(db: AsyncSession, token: str) -> CompanyInvitation:
    token_hash = hash_token(token)
    # RLS only exposes an invitation to someone who knows its token.
    await set_rls(db, invite_token_hash=token_hash)
    invitation = await db.scalar(
        select(CompanyInvitation).where(CompanyInvitation.token_hash == token_hash)
    )
    if (
        invitation is None
        or invitation.accepted_at is not None
        or invitation.revoked_at is not None
        or invitation.expires_at <= _now()
    ):
        raise AppError(404, "invitation_invalid", "This invitation is invalid or has expired")
    return invitation


async def preview_invitation(db: AsyncSession, token: str) -> InvitationPreview:
    invitation = await _load_invitation_by_token(db, token)
    company = await db.get(Company, invitation.company_id)
    assert company is not None
    return InvitationPreview(
        company_name=company.name, role=invitation.role, email=invitation.email
    )


async def accept_invitation(db: AsyncSession, ctx: RequestContext, token: str) -> None:
    if ctx.account_type is not AccountType.company_member:
        raise forbidden("Only company accounts can join a company", code="company_only")
    invitation = await _load_invitation_by_token(db, token)
    if invitation.email.lower() != ctx.user.email.lower():
        raise forbidden(
            "This invitation was sent to a different email address",
            code="invitation_email_mismatch",
        )
    if ctx.company_id is not None:
        raise conflict("already_in_company", "You already belong to a company")

    await set_rls(db, company_id=invitation.company_id)
    invitation.accepted_at = _now()
    previous = await db.scalar(
        select(CompanyMember).where(
            CompanyMember.company_id == invitation.company_id, CompanyMember.user_id == ctx.user_id
        )
    )
    if previous is not None:  # re-joining after removal
        previous.status, previous.role = MemberStatus.active, invitation.role
        previous.invited_by, previous.joined_at = invitation.invited_by, _now()
    else:
        db.add(
            CompanyMember(
                company_id=invitation.company_id,
                user_id=ctx.user_id,
                role=invitation.role,
                invited_by=invitation.invited_by,
            )
        )
    ctx.company_id, ctx.company_role = invitation.company_id, invitation.role
    await audit.record(
        db,
        ctx,
        "member.joined",
        target_type="invitation",
        target_id=invitation.id,
        metadata={"role": invitation.role.value},
    )
    await db.commit()
