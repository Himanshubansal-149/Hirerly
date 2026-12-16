import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.core.deps import (
    CompanyContext,
    SessionDep,
    SettingsDep,
    require_approved_company,
    require_student,
)
from app.core.rate_limit import client_ip, enforce
from app.db.models import User
from app.schemas.applications import ApplicationStatusOut
from app.schemas.common import Page
from app.schemas.jobs import ExperienceLevel, JobIn, JobOwnerOut, JobPublicOut, JobType, WorkMode
from app.services import applications as app_svc
from app.services import jobs as svc

router = APIRouter(prefix="/jobs", tags=["jobs"])

ApprovedCompany = Annotated[CompanyContext, Depends(require_approved_company)]
StudentUser = Annotated[User, Depends(require_student)]


# ---- Public ---------------------------------------------------------------------------------


@router.get("", response_model=Page[JobPublicOut])
async def search_jobs(
    request: Request,
    session: SessionDep,
    q: str | None = Query(None, max_length=100),
    location: str | None = Query(None, max_length=100),
    work_mode: WorkMode | None = None,
    job_type: JobType | None = None,
    experience_level: ExperienceLevel | None = None,
    skills: Annotated[list[str] | None, Query(max_length=10)] = None,
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0, le=10_000),
) -> Page[JobPublicOut]:
    """Public job search. Only active, unexpired jobs of approved companies."""
    enforce(request, "jobs_search", client_ip(request), limit=300, window_seconds=60)
    jobs, total = await svc.search_jobs(
        session,
        q=q or None,
        location=location or None,
        work_mode=work_mode,
        job_type=job_type,
        experience_level=experience_level,
        skills=[s.strip() for s in (skills or []) if s.strip()],
        limit=limit,
        offset=offset,
    )
    return Page(
        items=[JobPublicOut.model_validate(j) for j in jobs],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{job_id}", response_model=JobPublicOut)
async def get_job(job_id: uuid.UUID, session: SessionDep):
    return await svc.get_public_job(session, job_id)


# ---- Company (approved only) ----------------------------------------------------------------


@router.post("", response_model=JobOwnerOut, status_code=201)
async def create_job(body: JobIn, request: Request, ctx: ApprovedCompany, session: SessionDep):
    enforce(request, "job_create", str(ctx.user.id), limit=30, window_seconds=3600)
    return await svc.create_job(session, ctx.company.id, ctx.user, body)


@router.put("/{job_id}", response_model=JobOwnerOut)
async def update_job(job_id: uuid.UUID, body: JobIn, ctx: ApprovedCompany, session: SessionDep):
    return await svc.update_job(session, ctx.company.id, ctx.user, job_id, body)


@router.post("/{job_id}/publish", response_model=JobOwnerOut)
async def publish_job(
    job_id: uuid.UUID, ctx: ApprovedCompany, session: SessionDep, settings: SettingsDep
):
    return await svc.publish_job(session, ctx.company.id, ctx.user, job_id, settings)


@router.post("/{job_id}/pause", response_model=JobOwnerOut)
async def pause_job(job_id: uuid.UUID, ctx: ApprovedCompany, session: SessionDep):
    return await svc.pause_job(session, ctx.company.id, ctx.user, job_id)


@router.post("/{job_id}/close", response_model=JobOwnerOut)
async def close_job(job_id: uuid.UUID, ctx: ApprovedCompany, session: SessionDep):
    return await svc.close_job(session, ctx.company.id, ctx.user, job_id)


# ---- Students -------------------------------------------------------------------------------


@router.post("/{job_id}/apply", response_model=ApplicationStatusOut, status_code=201)
async def apply(job_id: uuid.UUID, request: Request, user: StudentUser, session: SessionDep):
    enforce(request, "apply", str(user.id), limit=30, window_seconds=3600)
    enforce(request, "apply_ip", client_ip(request), limit=100, window_seconds=3600)
    application = await app_svc.apply_to_job(session, user, job_id)
    return ApplicationStatusOut(
        id=application.id,
        status=application.status,
        status_changed_at=application.status_changed_at,
    )
