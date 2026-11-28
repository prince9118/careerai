from fastapi import APIRouter, Request, Response, status

from app.core.config import settings
from app.core.context import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    DB,
    REFRESH_COOKIE,
    CurrentContext,
    check_csrf,
    client_info,
)
from app.core.errors import AppError
from app.core.rate_limit import enforce
from app.core.security import generate_token
from app.modules.identity import service
from app.modules.identity.schemas import (
    ForgotPasswordIn,
    LoginIn,
    Me,
    OnboardingState,
    RegisterIn,
    ResetPasswordIn,
    TokenIn,
)

router = APIRouter(tags=["auth"])

# Path "/" so the Next.js proxy can renew sessions during page navigations.
REFRESH_PATH = "/"


def _set_cookie(
    response: Response, name: str, value: str, max_age: int, *, httponly: bool, path: str
) -> None:
    response.set_cookie(
        name,
        value,
        max_age=max_age,
        httponly=httponly,
        path=path,
        secure=settings.cookie_secure,
        domain=settings.cookie_domain,
        samesite="lax",
    )


def _set_auth_cookies(response: Response, tokens: service.IssuedTokens) -> None:
    refresh_age = settings.refresh_token_ttl_days * 86400
    _set_cookie(
        response,
        ACCESS_COOKIE,
        tokens.access_token,
        settings.access_token_ttl_seconds,
        httponly=True,
        path="/",
    )
    _set_cookie(
        response,
        REFRESH_COOKIE,
        tokens.refresh_token,
        refresh_age,
        httponly=True,
        path=REFRESH_PATH,
    )
    # Double-submit CSRF token: readable by JS, echoed in the X-CSRF-Token header.
    _set_cookie(response, CSRF_COOKIE, generate_token(16), refresh_age, httponly=False, path="/")


def _clear_auth_cookies(response: Response) -> None:
    for name, path in ((ACCESS_COOKIE, "/"), (REFRESH_COOKIE, REFRESH_PATH), (CSRF_COOKIE, "/")):
        response.delete_cookie(name, path=path, domain=settings.cookie_domain)


@router.post("/auth/register", status_code=status.HTTP_201_CREATED, response_model=Me)
async def register(data: RegisterIn, request: Request, response: Response, db: DB) -> Me:
    client = client_info(request)
    await enforce(request, "auth", f"register:{client.ip}")
    user, tokens = await service.register(db, data, client, request.app.state.email)
    _set_auth_cookies(response, tokens)
    return await service.build_me(db, user)


@router.post("/auth/login", response_model=Me)
async def login(data: LoginIn, request: Request, response: Response, db: DB) -> Me:
    client = client_info(request)
    await enforce(request, "auth", f"login:{client.ip}:{data.email}")
    user, tokens = await service.login(db, data, client)
    _set_auth_cookies(response, tokens)
    return await service.build_me(db, user)


@router.post("/auth/refresh", status_code=status.HTTP_204_NO_CONTENT)
async def refresh(request: Request, response: Response, db: DB) -> None:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise AppError(401, "refresh_invalid", "Session expired. Please log in again.")
    try:
        tokens = await service.refresh(db, token, client_info(request))
    except AppError:
        _clear_auth_cookies(response)
        raise
    _set_auth_cookies(response, tokens)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, db: DB) -> None:
    """Works even with an expired access token: the refresh cookie identifies the session."""
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        check_csrf(request)
        await service.logout(db, token)
    _clear_auth_cookies(response)


@router.get("/auth/me", response_model=Me)
async def me(ctx: CurrentContext, db: DB) -> Me:
    return await service.build_me(db, ctx.user)


@router.post("/auth/verify-email", status_code=status.HTTP_204_NO_CONTENT)
async def verify_email(data: TokenIn, request: Request, db: DB) -> None:
    await enforce(request, "auth", f"verify:{client_info(request).ip}")
    await service.verify_email(db, data.token)


@router.post("/auth/password/forgot", status_code=status.HTTP_204_NO_CONTENT)
async def forgot_password(data: ForgotPasswordIn, request: Request, db: DB) -> None:
    await enforce(request, "auth", f"forgot:{client_info(request).ip}:{data.email}")
    await service.forgot_password(db, data.email, request.app.state.email)


@router.post("/auth/password/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    data: ResetPasswordIn, request: Request, response: Response, db: DB
) -> None:
    await enforce(request, "auth", f"reset:{client_info(request).ip}")
    await service.reset_password(db, data.token, data.new_password)
    _clear_auth_cookies(response)


@router.get("/onboarding/state", response_model=OnboardingState)
async def onboarding(ctx: CurrentContext, db: DB) -> OnboardingState:
    return service.onboarding_state(await service.build_me(db, ctx.user))
