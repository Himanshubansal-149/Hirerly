from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.deps import CompanyContext, CurrentUser, SessionDep, require_company_member
from app.core.rate_limit import enforce
from app.schemas.companies import CompanyIn, CompanyOut
from app.services import companies as svc

router = APIRouter(prefix="/companies", tags=["companies"])


@router.post("", response_model=CompanyOut, status_code=201)
async def register_company(
    body: CompanyIn, request: Request, user: CurrentUser, session: SessionDep
):
    """Register a company. It stays `pending` until an admin approves it."""
    enforce(request, "company_register", str(user.id), limit=5, window_seconds=3600)
    return await svc.create_company(session, user, body)


@router.get("/me", response_model=CompanyOut)
async def get_my_company(ctx: Annotated[CompanyContext, Depends(require_company_member)]):
    return ctx.company


@router.put("/me", response_model=CompanyOut)
async def update_my_company(
    body: CompanyIn,
    ctx: Annotated[CompanyContext, Depends(require_company_member)],
    session: SessionDep,
):
    return await svc.update_company(session, ctx.user, body)
