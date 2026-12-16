import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.deps import CompanyContext, SessionDep, SettingsDep, require_approved_company
from app.core.deps import require_student as _require_student
from app.core.errors import AppError
from app.core.rate_limit import enforce
from app.db.models import User
from app.providers.storage import StorageClient, StorageError, get_storage
from app.schemas.applications import ApplicationStatusOut, StatusIn
from app.schemas.students import SignedUrlOut
from app.services import applications as svc
from app.services import audit

router = APIRouter(prefix="/applications", tags=["applications"])

ApprovedCompany = Annotated[CompanyContext, Depends(require_approved_company)]
StudentUser = Annotated[User, Depends(_require_student)]
StorageDep = Annotated[StorageClient, Depends(get_storage)]
RESUME_URL_TTL_SECONDS = 300


def _out(a) -> ApplicationStatusOut:
    return ApplicationStatusOut(id=a.id, status=a.status, status_changed_at=a.status_changed_at)


@router.patch("/{application_id}/status", response_model=ApplicationStatusOut)
async def change_status(
    application_id: uuid.UUID,
    body: StatusIn,
    request: Request,
    ctx: ApprovedCompany,
    session: SessionDep,
) -> ApplicationStatusOut:
    """Company: shortlist, reject or mark as contacted. Shortlisting reveals contact details."""
    enforce(request, "status_change", str(ctx.user.id), limit=600, window_seconds=3600)
    a = await svc.set_status(session, ctx.company.id, ctx.user, application_id, body.status)
    return _out(a)


@router.get("/{application_id}/resume-url", response_model=SignedUrlOut)
async def applicant_resume_url(
    application_id: uuid.UUID,
    request: Request,
    ctx: ApprovedCompany,
    session: SessionDep,
    storage: StorageDep,
    settings: SettingsDep,
) -> SignedUrlOut:
    """Company: a 5-minute link to the resume of an applicant to one of its own jobs."""
    enforce(request, "resume_view", str(ctx.user.id), limit=300, window_seconds=3600)
    path = await svc.resume_path_for_company(session, ctx.company.id, application_id)
    try:
        url = await storage.signed_url(settings.resume_bucket, path, RESUME_URL_TTL_SECONDS)
    except StorageError as exc:
        raise AppError(502, "storage_unavailable", "Could not open the resume right now.") from exc
    audit.record(
        session,
        actor_id=ctx.user.id,
        action="application.resume_viewed",
        entity_type="application",
        entity_id=application_id,
    )
    await session.commit()
    return SignedUrlOut(url=url, expires_in=RESUME_URL_TTL_SECONDS)


@router.post("/{application_id}/withdraw", response_model=ApplicationStatusOut)
async def withdraw(
    application_id: uuid.UUID, user: StudentUser, session: SessionDep
) -> ApplicationStatusOut:
    """Student: withdraw one of their own applications."""
    return _out(await svc.withdraw(session, user, application_id))
