"""Request context: who is calling, in which tenant, with which permissions.

Identity comes from the access JWT; roles and membership are always loaded from the
database so revocations take effect immediately.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db, set_rls
from app.core.enums import AccountType, CompanyRole, MemberStatus, UserStatus
from app.core.errors import AppError, forbidden, unauthenticated
from app.core.permissions import Permission, permissions_for
from app.core.security import decode_access_token, tokens_equal
from app.modules.candidates.models import CandidateProfile
from app.modules.companies.models import CompanyMember
from app.modules.identity.models import AuthSession, User

ACCESS_COOKIE = "cp_access"
REFRESH_COOKIE = "cp_refresh"
CSRF_COOKIE = "cp_csrf"
CSRF_HEADER = "X-CSRF-Token"
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass(frozen=True)
class ClientInfo:
    ip: str | None
    user_agent: str | None
    request_id: str | None


@dataclass
class RequestContext:
    user: User
    session_id: uuid.UUID
    client: ClientInfo
    candidate_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    company_role: CompanyRole | None = None
    permissions: frozenset[Permission] = field(default_factory=frozenset)

    @property
    def user_id(self) -> uuid.UUID:
        return self.user.id

    @property
    def account_type(self) -> AccountType:
        return self.user.account_type

    def has(self, perm: Permission) -> bool:
        return perm in self.permissions

    def require(self, perm: Permission) -> None:
        if perm not in self.permissions:
            raise forbidden()


def client_info(request: Request) -> ClientInfo:
    ua = request.headers.get("user-agent")
    return ClientInfo(
        ip=request.client.host if request.client else None,
        user_agent=ua[:500] if ua else None,
        request_id=getattr(request.state, "request_id", None),
    )


def check_csrf(request: Request) -> None:
    if request.method in _SAFE_METHODS:
        return
    cookie = request.cookies.get(CSRF_COOKIE)
    header = request.headers.get(CSRF_HEADER)
    if not cookie or not header or not tokens_equal(cookie, header):
        raise AppError(403, "csrf_failed", "Missing or invalid CSRF token")


async def get_context(
    request: Request, db: Annotated[AsyncSession, Depends(get_db)]
) -> RequestContext:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise unauthenticated()
    claims = decode_access_token(token)
    if claims is None:
        raise AppError(401, "token_invalid", "Access token is invalid or expired")
    check_csrf(request)

    user_id = uuid.UUID(claims["sub"])
    session_id = uuid.UUID(claims["sid"])
    await set_rls(db, user_id=user_id)

    auth_session = await db.get(AuthSession, session_id)
    now = datetime.now(UTC)
    if (
        auth_session is None
        or auth_session.user_id != user_id
        or auth_session.revoked_at is not None
        or auth_session.expires_at <= now
    ):
        raise AppError(401, "session_revoked", "Session is no longer valid")

    user = await db.get(User, user_id)
    if user is None or user.status is not UserStatus.active:
        raise AppError(401, "session_revoked", "Session is no longer valid")

    ctx = RequestContext(user=user, session_id=session_id, client=client_info(request))

    if user.account_type is AccountType.candidate:
        ctx.candidate_id = await db.scalar(
            select(CandidateProfile.id).where(CandidateProfile.user_id == user.id)
        )
        await set_rls(db, candidate_id=ctx.candidate_id)
    elif user.account_type is AccountType.company_member:
        row = (
            await db.execute(
                select(CompanyMember.company_id, CompanyMember.role).where(
                    CompanyMember.user_id == user.id,
                    CompanyMember.status == MemberStatus.active,
                )
            )
        ).first()
        if row is not None:
            ctx.company_id, ctx.company_role = row.company_id, row.role
            await set_rls(db, company_id=ctx.company_id)

    ctx.permissions = permissions_for(user.account_type, ctx.company_role)
    return ctx


CurrentContext = Annotated[RequestContext, Depends(get_context)]
DB = Annotated[AsyncSession, Depends(get_db)]


def require_candidate(ctx: CurrentContext) -> RequestContext:
    if ctx.account_type is not AccountType.candidate or ctx.candidate_id is None:
        raise forbidden("This endpoint is for candidate accounts", code="candidate_only")
    return ctx


def require_company(*perms: Permission):
    """Caller must be an active member of a company and hold every listed permission."""

    def _dep(ctx: CurrentContext) -> RequestContext:
        if ctx.account_type is not AccountType.company_member:
            raise forbidden("This endpoint is for company accounts", code="company_only")
        if ctx.company_id is None:
            raise forbidden("You are not a member of a company yet", code="no_company")
        for p in perms:
            ctx.require(p)
        return ctx

    return _dep


CandidateContext = Annotated[RequestContext, Depends(require_candidate)]


async def optional_context(
    request: Request, db: Annotated[AsyncSession, Depends(get_db)]
) -> RequestContext | None:
    """The caller's context when signed in, else None (for public endpoints)."""
    if not request.cookies.get(ACCESS_COOKIE):
        return None
    try:
        return await get_context(request, db)
    except AppError as e:
        if e.status == 401:
            return None
        raise
