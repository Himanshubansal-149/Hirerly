"""Applications: applying, the status state machine, and the company's applicant view.

Status flow (ARCHITECTURE.md 2.1 / 2.2):
  applied -> interview_pending -> interview_completed      (Phase 3 sets these)
  company: applied | interview_completed -> shortlisted | rejected
           shortlisted -> contacted | rejected;  contacted -> rejected;  rejected -> shortlisted
  student: any open status -> withdrawn
Contact details (email, phone) are revealed only for shortlisted or contacted applicants.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import Application, Company, Job, StudentProfile, User
from app.schemas.applications import ApplicantOut, ApplicantStudent, StudentApplicationOut
from app.services import audit
from app.services.jobs import get_owned_job, get_public_job

COMPANY_TRANSITIONS: dict[str, set[str]] = {
    "applied": {"shortlisted", "rejected"},
    "interview_pending": {"rejected"},
    "interview_completed": {"shortlisted", "rejected"},
    "shortlisted": {"contacted", "rejected"},
    "contacted": {"rejected"},
    "rejected": {"shortlisted"},
    "withdrawn": set(),
}
STUDENT_WITHDRAWABLE = {
    "applied",
    "interview_pending",
    "interview_completed",
    "shortlisted",
    "contacted",
}
CONTACT_VISIBLE_STATUSES = {"shortlisted", "contacted"}


def can_company_set(current: str, new: str) -> bool:
    return new in COMPANY_TRANSITIONS.get(current, set())


async def apply_to_job(session: AsyncSession, student: User, job_id: uuid.UUID) -> Application:
    profile = await session.scalar(
        select(StudentProfile).where(StudentProfile.user_id == student.id)
    )
    if profile is None:
        raise AppError(409, "profile_required", "Create your profile before applying.")
    if not profile.resume_path:
        raise AppError(409, "resume_required", "Upload your resume before applying.")
    job = await get_public_job(session, job_id)

    # Phase 3: compute match_score / match_breakdown here and, when screening is enabled and
    # the score reaches job.match_threshold, create an interview invite (interview_pending).
    result = await session.execute(
        insert(Application)
        .values(job_id=job.id, student_id=student.id, status="applied")
        .on_conflict_do_nothing(constraint="applications_job_student_key")
        .returning(Application.id)
    )
    app_id = result.scalar_one_or_none()
    if app_id is None:
        raise AppError(409, "already_applied", "You have already applied to this job.")
    await session.commit()
    application = await session.get(Application, app_id)
    assert application is not None
    return application


async def list_student_applications(
    session: AsyncSession, student_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[StudentApplicationOut], int]:
    where = [Application.student_id == student_id]
    total = await session.scalar(select(func.count()).select_from(Application).where(*where))
    rows = await session.execute(
        select(Application, Job, Company.name)
        .join(Job, Job.id == Application.job_id)
        .join(Company, Company.id == Job.company_id)
        .where(*where)
        .order_by(Application.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    items = [
        StudentApplicationOut(
            id=a.id,
            status=a.status,
            applied_at=a.created_at,
            status_changed_at=a.status_changed_at,
            job_id=j.id,
            job_title=j.title,
            job_status=j.status,
            company_name=company_name,
            job_type=j.job_type,
            work_mode=j.work_mode,
            location=j.location,
        )
        for a, j, company_name in rows.all()
    ]
    return items, total or 0


async def withdraw(session: AsyncSession, student: User, application_id: uuid.UUID) -> Application:
    application = await session.scalar(
        select(Application)
        .where(Application.id == application_id, Application.student_id == student.id)
        .with_for_update()
    )
    if application is None:
        raise AppError(404, "application_not_found", "Application not found.")
    if application.status not in STUDENT_WITHDRAWABLE:
        raise AppError(
            409, "invalid_transition", f"A {application.status} application cannot be withdrawn."
        )
    application.status = "withdrawn"
    application.status_changed_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(application)
    return application


# ---- Company side ---------------------------------------------------------------------------


async def list_applicants(
    session: AsyncSession,
    company_id: uuid.UUID,
    job_id: uuid.UUID,
    status: str | None,
    limit: int,
    offset: int,
) -> tuple[list[ApplicantOut], int]:
    await get_owned_job(session, company_id, job_id)
    where = [Application.job_id == job_id]
    where.append(Application.status == status if status else Application.status != "withdrawn")
    total = await session.scalar(select(func.count()).select_from(Application).where(*where))
    rows = await session.execute(
        select(Application, StudentProfile, User.email)
        .join(StudentProfile, StudentProfile.user_id == Application.student_id)
        .join(User, User.id == Application.student_id)
        .where(*where)
        # Best match first once Phase 3 fills match_score; until then, first come first.
        .order_by(Application.match_score.desc().nulls_last(), Application.created_at.asc())
        .limit(limit)
        .offset(offset)
    )
    items = []
    for a, p, email in rows.all():
        visible = a.status in CONTACT_VISIBLE_STATUSES
        items.append(
            ApplicantOut(
                id=a.id,
                status=a.status,
                match_score=a.match_score,
                match_breakdown=a.match_breakdown,
                applied_at=a.created_at,
                status_changed_at=a.status_changed_at,
                contact_visible=visible,
                student=ApplicantStudent(
                    full_name=p.full_name,
                    college_name=p.college_name,
                    college_verified=p.college_verified,
                    degree=p.degree,
                    branch=p.branch,
                    graduation_year=p.graduation_year,
                    cgpa=p.cgpa,
                    skills=p.skills,
                    projects=p.projects,
                    links=p.links,
                    preferred_locations=p.preferred_locations,
                    has_resume=bool(p.resume_path),
                    email=email if visible else None,
                    phone=p.phone if visible else None,
                ),
            )
        )
    return items, total or 0


async def get_company_application(
    session: AsyncSession, company_id: uuid.UUID, application_id: uuid.UUID, *, lock: bool = False
) -> tuple[Application, Job]:
    """An application to one of this company's jobs, else 404."""
    stmt = (
        select(Application, Job)
        .join(Job, Job.id == Application.job_id)
        .where(Application.id == application_id, Job.company_id == company_id)
    )
    if lock:
        stmt = stmt.with_for_update(of=Application)
    row = (await session.execute(stmt)).first()
    if row is None:
        raise AppError(404, "application_not_found", "Application not found.")
    return row[0], row[1]


async def set_status(
    session: AsyncSession,
    company_id: uuid.UUID,
    actor: User,
    application_id: uuid.UUID,
    new_status: str,
) -> Application:
    application, job = await get_company_application(session, company_id, application_id, lock=True)
    if job.status == "removed":
        raise AppError(409, "job_removed", "This job was removed by an admin.")
    if not can_company_set(application.status, new_status):
        raise AppError(
            409,
            "invalid_transition",
            f"Cannot change an application from {application.status} to {new_status}.",
            {"from": application.status, "to": new_status},
        )
    previous = application.status
    application.status = new_status
    application.status_changed_at = datetime.now(UTC)
    audit.record(
        session,
        actor_id=actor.id,
        action="application.status_changed",
        entity_type="application",
        entity_id=application.id,
        meta={"from": previous, "to": new_status},
    )
    await session.commit()
    await session.refresh(application)
    return application


async def resume_path_for_company(
    session: AsyncSession, company_id: uuid.UUID, application_id: uuid.UUID
) -> str:
    application, _job = await get_company_application(session, company_id, application_id)
    path = await session.scalar(
        select(StudentProfile.resume_path).where(StudentProfile.user_id == application.student_id)
    )
    if not path:
        raise AppError(404, "resume_not_found", "This applicant has no resume.")
    return path
