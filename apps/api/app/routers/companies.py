import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request

from app.core.deps import (
    CompanyContext,
    CurrentUser,
    SessionDep,
    require_approved_company,
    require_company_member,
)
from app.core.rate_limit import enforce
from app.schemas.applications import ApplicantOut
from app.schemas.common import Page
from app.schemas.companies import CompanyIn, CompanyOut
from app.schemas.jobs import JobOwnerListItem, JobOwnerOut
from app.services import applications as app_svc
from app.services import companies as svc
from app.services import jobs as job_svc

ApprovedCompany = Annotated[CompanyContext, Depends(require_approved_company)]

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


@router.get("/me/jobs", response_model=Page[JobOwnerListItem])
async def my_jobs(
    ctx: ApprovedCompany,
    session: SessionDep,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> Page[JobOwnerListItem]:
    rows, total = await job_svc.list_company_jobs(session, ctx.company.id, limit, offset)
    items = [
        JobOwnerListItem(**JobOwnerOut.model_validate(job).model_dump(), applicant_count=n)
        for job, n in rows
    ]
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/me/jobs/{job_id}", response_model=JobOwnerOut)
async def my_job(job_id: uuid.UUID, ctx: ApprovedCompany, session: SessionDep):
    return await job_svc.get_owned_job(session, ctx.company.id, job_id)


@router.get("/me/jobs/{job_id}/applicants", response_model=Page[ApplicantOut])
async def applicants(
    job_id: uuid.UUID,
    ctx: ApprovedCompany,
    session: SessionDep,
    status: Literal[
        "applied",
        "interview_pending",
        "interview_completed",
        "shortlisted",
        "rejected",
        "contacted",
        "withdrawn",
    ]
    | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> Page[ApplicantOut]:
    """Applicants to one of this company's jobs, best match first. Withdrawn ones are hidden
    unless asked for. Email and phone appear only for shortlisted or contacted applicants."""
    items, total = await app_svc.list_applicants(
        session, ctx.company.id, job_id, status, limit, offset
    )
    return Page(items=items, total=total, limit=limit, offset=offset)
