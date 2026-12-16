import uuid
from typing import Literal

from fastapi import APIRouter, Query

from app.core.deps import AdminUser, SessionDep
from app.schemas.common import Page
from app.schemas.companies import AdminCompanyOut, CompanyOut, RejectIn
from app.services import companies as svc

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/companies", response_model=Page[AdminCompanyOut])
async def list_companies(
    admin: AdminUser,
    session: SessionDep,
    status: Literal["pending", "approved", "rejected", "suspended"] | None = "pending",
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> Page[AdminCompanyOut]:
    items, total = await svc.list_companies(session, status, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.post("/companies/{company_id}/approve", response_model=CompanyOut)
async def approve_company(company_id: uuid.UUID, admin: AdminUser, session: SessionDep):
    return await svc.approve_company(session, admin, company_id)


@router.post("/companies/{company_id}/reject", response_model=CompanyOut)
async def reject_company(
    company_id: uuid.UUID, body: RejectIn, admin: AdminUser, session: SessionDep
):
    return await svc.reject_company(session, admin, company_id, body.reason)
