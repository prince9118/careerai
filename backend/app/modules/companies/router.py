import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.core.context import DB, CurrentContext, RequestContext, require_company
from app.core.permissions import Permission as P
from app.modules.companies import service
from app.modules.companies.schemas import (
    CompanyIn,
    CompanyOut,
    CompanyUpdate,
    InvitationIn,
    InvitationOut,
    InvitationPreview,
    MemberOut,
    MemberRoleUpdate,
    PublicCompanyOut,
)
from app.modules.identity.schemas import Me
from app.modules.identity.service import build_me

router = APIRouter(tags=["companies"])


# One alias per permission so each route signature states exactly what it requires.
ViewerCtx = Annotated[RequestContext, Depends(require_company(P.company_view))]
CompanyEditorCtx = Annotated[RequestContext, Depends(require_company(P.company_update))]
RoleManagerCtx = Annotated[RequestContext, Depends(require_company(P.member_update_role))]
MemberRemoverCtx = Annotated[RequestContext, Depends(require_company(P.member_remove))]
InviteViewerCtx = Annotated[RequestContext, Depends(require_company(P.member_view_invitations))]
InviterCtx = Annotated[RequestContext, Depends(require_company(P.member_invite))]


@router.post("/companies", status_code=status.HTTP_201_CREATED, response_model=CompanyOut)
async def create_company(data: CompanyIn, ctx: CurrentContext, db: DB) -> CompanyOut:
    return CompanyOut.model_validate(await service.create_company(db, ctx, data))


@router.get("/companies/{slug}", response_model=PublicCompanyOut)
async def public_company(slug: str, db: DB) -> PublicCompanyOut:
    return PublicCompanyOut.model_validate(await service.get_public_company(db, slug))


@router.get("/company/profile", response_model=CompanyOut)
async def get_profile(ctx: ViewerCtx, db: DB) -> CompanyOut:
    return CompanyOut.model_validate(await service.get_company(db, ctx))


@router.patch("/company/profile", response_model=CompanyOut)
async def update_profile(data: CompanyUpdate, ctx: CompanyEditorCtx, db: DB) -> CompanyOut:
    return CompanyOut.model_validate(await service.update_company(db, ctx, data))


@router.get("/company/members", response_model=list[MemberOut])
async def list_members(ctx: ViewerCtx, db: DB) -> list[MemberOut]:
    return await service.list_members(db, ctx)


@router.patch("/company/members/{user_id}", response_model=MemberOut)
async def update_member(
    user_id: uuid.UUID, data: MemberRoleUpdate, ctx: RoleManagerCtx, db: DB
) -> MemberOut:
    return await service.update_member_role(db, ctx, user_id, data.role)


@router.delete("/company/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(user_id: uuid.UUID, ctx: MemberRemoverCtx, db: DB) -> None:
    await service.remove_member(db, ctx, user_id)


@router.get("/company/invitations", response_model=list[InvitationOut])
async def list_invitations(ctx: InviteViewerCtx, db: DB) -> list[InvitationOut]:
    return [InvitationOut.model_validate(i) for i in await service.list_invitations(db, ctx)]


@router.post(
    "/company/invitations", status_code=status.HTTP_201_CREATED, response_model=InvitationOut
)
async def create_invitation(
    data: InvitationIn, request: Request, ctx: InviterCtx, db: DB
) -> InvitationOut:
    inv = await service.create_invitation(db, ctx, data.email, data.role, request.app.state.email)
    return InvitationOut.model_validate(inv)


@router.delete("/company/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(invitation_id: uuid.UUID, ctx: InviterCtx, db: DB) -> None:
    await service.revoke_invitation(db, ctx, invitation_id)


@router.get("/invitations/{token}", response_model=InvitationPreview)
async def preview_invitation(token: str, db: DB) -> InvitationPreview:
    return await service.preview_invitation(db, token)


@router.post("/invitations/{token}/accept", response_model=Me)
async def accept_invitation(token: str, ctx: CurrentContext, db: DB) -> Me:
    await service.accept_invitation(db, ctx, token)
    return await build_me(db, ctx.user)
