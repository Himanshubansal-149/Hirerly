from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, UploadFile

from app.core.deps import CurrentUser, SessionDep, SettingsDep, require_student
from app.core.errors import AppError
from app.core.rate_limit import enforce
from app.db.models import User
from app.providers.storage import StorageClient, StorageError, get_storage
from app.schemas.applications import StudentApplicationOut
from app.schemas.common import Page
from app.schemas.students import SignedUrlOut, StudentProfileIn, StudentProfileOut
from app.services import applications as app_svc
from app.services import students as svc

router = APIRouter(prefix="/students", tags=["students"])

StudentUser = Annotated[User, Depends(require_student)]
StorageDep = Annotated[StorageClient, Depends(get_storage)]

RESUME_URL_TTL_SECONDS = 300


@router.get("/me", response_model=StudentProfileOut)
async def get_my_profile(user: StudentUser, session: SessionDep):
    profile = await svc.get_profile(session, user.id)
    if profile is None:
        raise AppError(404, "profile_not_found", "You have not created a profile yet.")
    return profile


@router.put("/me", response_model=StudentProfileOut)
async def put_my_profile(body: StudentProfileIn, user: CurrentUser, session: SessionDep):
    # Any signed-in user without a role may create a student profile (this makes them a
    # student); users with another role get 409 role_conflict.
    return await svc.upsert_profile(session, user, body)


@router.post("/me/resume", response_model=StudentProfileOut)
async def upload_resume(
    file: UploadFile,
    request: Request,
    user: StudentUser,
    session: SessionDep,
    storage: StorageDep,
    settings: SettingsDep,
):
    enforce(request, "resume_upload", str(user.id), limit=10, window_seconds=3600)
    # Read at most one byte more than allowed so oversized files are rejected cheaply.
    data = await file.read(settings.max_resume_bytes + 1)
    svc.validate_resume(data, file.content_type, settings.max_resume_bytes)
    return await svc.store_resume(
        session, storage, settings.resume_bucket, user, data, file.filename
    )


@router.get("/me/resume-url", response_model=SignedUrlOut)
async def my_resume_url(
    user: StudentUser, session: SessionDep, storage: StorageDep, settings: SettingsDep
) -> SignedUrlOut:
    profile = await svc.get_profile(session, user.id)
    if profile is None or not profile.resume_path:
        raise AppError(404, "resume_not_found", "You have not uploaded a resume yet.")
    try:
        url = await storage.signed_url(
            settings.resume_bucket, profile.resume_path, RESUME_URL_TTL_SECONDS
        )
    except StorageError as exc:
        raise AppError(502, "storage_unavailable", "Could not open the resume right now.") from exc
    return SignedUrlOut(url=url, expires_in=RESUME_URL_TTL_SECONDS)


@router.get("/me/applications", response_model=Page[StudentApplicationOut])
async def my_applications(
    user: StudentUser,
    session: SessionDep,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> Page[StudentApplicationOut]:
    items, total = await app_svc.list_student_applications(session, user.id, limit, offset)
    return Page(items=items, total=total, limit=limit, offset=offset)
