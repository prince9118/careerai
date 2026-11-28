import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.context import ClientInfo
from app.core.db import set_rls
from app.core.email import Email, EmailSender
from app.core.enums import (
    AccountType,
    ConsentType,
    MemberStatus,
    TokenPurpose,
    UserStatus,
)
from app.core.errors import AppError, conflict
from app.core.ids import uuid7
from app.core.security import (
    create_access_token,
    generate_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    tokens_equal,
    verify_password,
)
from app.modules.candidates.models import CandidateProfile
from app.modules.companies.models import Company, CompanyMember
from app.modules.identity.models import AuthSession, Consent, User, UserToken
from app.modules.identity.schemas import (
    LoginIn,
    Me,
    MeCandidate,
    MeCompany,
    OnboardingState,
    OnboardingStep,
    RegisterIn,
)


@dataclass
class IssuedTokens:
    access_token: str
    refresh_token: str
    session_id: uuid.UUID


def _now() -> datetime:
    return datetime.now(UTC)


async def _issue_session(
    db: AsyncSession, user: User, client: ClientInfo, family_id: uuid.UUID | None = None
) -> IssuedTokens:
    secret = generate_token()
    session = AuthSession(
        id=uuid7(),
        user_id=user.id,
        family_id=family_id or uuid7(),
        token_hash=hash_token(secret),
        expires_at=_now() + timedelta(days=settings.refresh_token_ttl_days),
        ip=client.ip,
        user_agent=client.user_agent,
    )
    db.add(session)
    return IssuedTokens(
        access_token=create_access_token(user.id, session.id),
        refresh_token=f"{session.id}.{secret}",
        session_id=session.id,
    )


async def _create_user_token(db: AsyncSession, user: User, purpose: TokenPurpose) -> str:
    token = generate_token()
    db.add(
        UserToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_token(token),
            expires_at=_now() + timedelta(hours=settings.email_token_ttl_hours),
        )
    )
    return token


async def register(
    db: AsyncSession, data: RegisterIn, client: ClientInfo, mailer: EmailSender
) -> tuple[User, IssuedTokens]:
    if data.accept_terms_version != settings.terms_version:
        raise AppError(422, "terms_outdated", "Please accept the current terms of service")

    user = User(
        id=uuid7(),
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        account_type=data.account_type,
    )
    await set_rls(db, user_id=user.id)
    db.add(user)
    try:
        await db.flush()
    except IntegrityError as e:
        await db.rollback()
        raise conflict("email_taken", "An account with this email already exists") from e

    if user.account_type is AccountType.candidate:
        profile = CandidateProfile(id=uuid7(), user_id=user.id)
        db.add(profile)
        await set_rls(db, candidate_id=profile.id)

    for ctype, version in (
        (ConsentType.terms, settings.terms_version),
        (ConsentType.privacy, settings.privacy_version),
    ):
        db.add(
            Consent(
                user_id=user.id, consent_type=ctype, version=version, granted=True, ip=client.ip
            )
        )

    verify_token = await _create_user_token(db, user, TokenPurpose.email_verify)
    tokens = await _issue_session(db, user, client)
    user.last_login_at = _now()
    await db.commit()

    await mailer.send(
        Email(
            to=user.email,
            subject="Verify your CareerPilot email",
            text=f"Hi {user.full_name},\n\nConfirm your email address:\n"
            f"{settings.frontend_url}/verify-email?token={verify_token}\n",
        )
    )
    return user, tokens


async def login(db: AsyncSession, data: LoginIn, client: ClientInfo) -> tuple[User, IssuedTokens]:
    user = await db.scalar(select(User).where(User.email == data.email))
    # verify_password runs even when the user is missing, to equalise timing.
    ok = verify_password(user.password_hash if user else None, data.password)
    if user is None or not ok:
        raise AppError(401, "invalid_credentials", "Email or password is incorrect")
    if user.status is not UserStatus.active:
        raise AppError(403, "account_inactive", "This account is not active")

    await set_rls(db, user_id=user.id)
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(data.password)
    tokens = await _issue_session(db, user, client)
    user.last_login_at = _now()
    await db.commit()
    return user, tokens


async def refresh(db: AsyncSession, refresh_token: str, client: ClientInfo) -> IssuedTokens:
    invalid = AppError(401, "refresh_invalid", "Session expired. Please log in again.")
    sid_str, _, secret = refresh_token.partition(".")
    try:
        sid = uuid.UUID(sid_str)
    except ValueError as e:
        raise invalid from e
    if not secret:
        raise invalid

    session = await db.get(AuthSession, sid, with_for_update=True)
    if session is None or not tokens_equal(session.token_hash, hash_token(secret)):
        raise invalid

    now = _now()
    if session.revoked_at is not None:
        # A rotated token was presented again. Within a short grace window this is a
        # benign race (two tabs refreshing at once); otherwise treat it as token theft.
        grace = timedelta(seconds=settings.refresh_reuse_grace_seconds)
        family_alive = await db.scalar(
            select(AuthSession.id).where(
                AuthSession.family_id == session.family_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
            )
        )
        if now - session.revoked_at > grace or family_alive is None:
            await db.execute(
                update(AuthSession)
                .where(AuthSession.family_id == session.family_id, AuthSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            await db.commit()
            raise AppError(401, "refresh_reused", "Session expired. Please log in again.")
    elif session.expires_at <= now:
        raise invalid
    else:
        session.revoked_at = now

    user = await db.get(User, session.user_id)
    if user is None or user.status is not UserStatus.active:
        raise invalid
    tokens = await _issue_session(db, user, client, family_id=session.family_id)
    await db.commit()
    return tokens


async def logout(db: AsyncSession, refresh_token: str) -> None:
    """Revoke the whole session family of the presented refresh token (idempotent)."""
    sid_str, _, secret = refresh_token.partition(".")
    try:
        sid = uuid.UUID(sid_str)
    except ValueError:
        return
    session = await db.get(AuthSession, sid)
    if session is None or not secret or not tokens_equal(session.token_hash, hash_token(secret)):
        return
    await db.execute(
        update(AuthSession)
        .where(AuthSession.family_id == session.family_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    await db.commit()


async def _consume_user_token(db: AsyncSession, token: str, purpose: TokenPurpose) -> User:
    row = await db.scalar(
        select(UserToken)
        .where(UserToken.token_hash == hash_token(token), UserToken.purpose == purpose)
        .with_for_update()
    )
    if row is None or row.used_at is not None or row.expires_at <= _now():
        raise AppError(400, "token_invalid", "This link is invalid or has expired")
    row.used_at = _now()
    user = await db.get(User, row.user_id)
    if user is None:
        raise AppError(400, "token_invalid", "This link is invalid or has expired")
    await set_rls(db, user_id=user.id)
    return user


async def verify_email(db: AsyncSession, token: str) -> None:
    user = await _consume_user_token(db, token, TokenPurpose.email_verify)
    if user.email_verified_at is None:
        user.email_verified_at = _now()
    await db.commit()


async def forgot_password(db: AsyncSession, email: str, mailer: EmailSender) -> None:
    user = await db.scalar(select(User).where(User.email == email))
    if user is None or user.status is not UserStatus.active:
        return  # never reveal whether an account exists
    token = await _create_user_token(db, user, TokenPurpose.password_reset)
    await db.commit()
    await mailer.send(
        Email(
            to=user.email,
            subject="Reset your CareerPilot password",
            text=f"Reset your password (valid {settings.email_token_ttl_hours}h):\n"
            f"{settings.frontend_url}/reset-password?token={token}\n\n"
            "If you did not request this, you can ignore this email.",
        )
    )


async def reset_password(db: AsyncSession, token: str, new_password: str) -> None:
    user = await _consume_user_token(db, token, TokenPurpose.password_reset)
    user.password_hash = hash_password(new_password)
    # Changing the password signs out every device.
    await db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    await db.commit()


async def build_me(db: AsyncSession, user: User) -> Me:
    me = Me(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        account_type=user.account_type,
        email_verified=user.email_verified_at is not None,
    )
    if user.account_type is AccountType.candidate:
        profile = await db.scalar(
            select(CandidateProfile).where(CandidateProfile.user_id == user.id)
        )
        if profile is not None:
            me.candidate = MeCandidate(
                id=profile.id,
                onboarding_completed=profile.onboarding_completed_at is not None,
                visibility=profile.visibility,
            )
    elif user.account_type is AccountType.company_member:
        row = (
            await db.execute(
                select(Company.id, Company.name, Company.slug, CompanyMember.role)
                .join(CompanyMember, CompanyMember.company_id == Company.id)
                .where(
                    CompanyMember.user_id == user.id, CompanyMember.status == MemberStatus.active
                )
            )
        ).first()
        if row is not None:
            me.company = MeCompany(id=row.id, name=row.name, slug=row.slug, role=row.role)
    return me


def onboarding_state(me: Me) -> OnboardingState:
    steps = [OnboardingStep(key="account", done=True)]
    if me.account_type is AccountType.candidate:
        steps.append(
            OnboardingStep(
                key="profile", done=bool(me.candidate and me.candidate.onboarding_completed)
            )
        )
    else:
        steps.append(OnboardingStep(key="company", done=me.company is not None))
    next_step = next((s.key for s in steps if not s.done), None)
    return OnboardingState(account_type=me.account_type, steps=steps, next_step=next_step)
