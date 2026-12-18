"""Job postings: company CRUD and lifecycle, public search, admin removal.

Lifecycle: draft -> active <-> paused; draft/active/paused -> closed; any -> removed (admin).
Only `active`, unexpired jobs of `approved` companies are public.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import Select, and_, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager

from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import Application, Company, Job, User
from app.schemas.jobs import JobIn
from app.services import audit
from app.services.embedding_sync import refresh_job_embedding

EDITABLE_STATUSES = {"draft", "active", "paused"}


def _now() -> datetime:
    return datetime.now(UTC)


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def public_filters(now: datetime):
    return [
        Job.status == "active",
        or_(Job.expires_at.is_(None), Job.expires_at > now),
        Company.status == "approved",
    ]


async def search_jobs(
    session: AsyncSession,
    *,
    q: str | None,
    location: str | None,
    work_mode: str | None,
    job_type: str | None,
    experience_level: str | None,
    skills: list[str],
    limit: int,
    offset: int,
) -> tuple[list[Job], int]:
    where = public_filters(_now())
    if q:
        like = f"%{_escape_like(q.strip())}%"
        where.append(
            or_(
                Job.title.ilike(like, escape="\\"),
                Job.description.ilike(like, escape="\\"),
                Company.name.ilike(like, escape="\\"),
            )
        )
    if location:
        where.append(Job.location.ilike(f"%{_escape_like(location.strip())}%", escape="\\"))
    if work_mode:
        where.append(Job.work_mode == work_mode)
    if job_type:
        where.append(Job.job_type == job_type)
    if experience_level:
        where.append(Job.experience_level == experience_level)
    if skills:
        # Any of the requested skills, case-insensitive.
        where.append(
            text(
                "EXISTS (SELECT 1 FROM unnest(jobs.required_skills) AS s "
                "WHERE lower(s) = ANY(:skills))"
            ).bindparams(skills=[s.lower() for s in skills])
        )

    base: Select = select(Job).join(Company, Company.id == Job.company_id).where(and_(*where))
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = await session.scalars(
        base.options(contains_eager(Job.company))
        .order_by(Job.published_at.desc().nulls_last(), Job.id)
        .limit(limit)
        .offset(offset)
    )
    return list(rows.unique()), total or 0


async def get_public_job(session: AsyncSession, job_id: uuid.UUID) -> Job:
    job = await session.scalar(
        select(Job)
        .join(Company, Company.id == Job.company_id)
        .options(contains_eager(Job.company))
        .where(Job.id == job_id, *public_filters(_now()))
    )
    if job is None:
        raise AppError(404, "job_not_found", "This job does not exist or is no longer open.")
    return job


# ---- Company-owned jobs ---------------------------------------------------------------------


async def get_owned_job(
    session: AsyncSession, company_id: uuid.UUID, job_id: uuid.UUID, *, lock: bool = False
) -> Job:
    """404 (not 403) for other companies' jobs, so ids of other jobs leak nothing."""
    stmt = select(Job).where(Job.id == job_id, Job.company_id == company_id)
    if lock:
        stmt = stmt.with_for_update()
    job = await session.scalar(stmt)
    if job is None:
        raise AppError(404, "job_not_found", "Job not found.")
    return job


def _apply(job: Job, data: JobIn) -> None:
    for key, value in data.model_dump().items():
        setattr(job, key, value)


async def create_job(session: AsyncSession, company_id: uuid.UUID, actor: User, data: JobIn) -> Job:
    job = Job(company_id=company_id, status="draft")
    _apply(job, data)
    await refresh_job_embedding(job)
    session.add(job)
    await session.flush()
    audit.record(
        session, actor_id=actor.id, action="job.created", entity_type="job", entity_id=job.id
    )
    await session.commit()
    await session.refresh(job)
    return job


async def update_job(
    session: AsyncSession, company_id: uuid.UUID, actor: User, job_id: uuid.UUID, data: JobIn
) -> Job:
    job = await get_owned_job(session, company_id, job_id, lock=True)
    if job.status not in EDITABLE_STATUSES:
        raise AppError(409, "job_not_editable", f"A {job.status} job cannot be edited.")
    if job.status == "active" and data.expires_at is not None and data.expires_at <= _now():
        raise AppError(409, "invalid_expiry", "The expiry date must be in the future.")
    _apply(job, data)
    await refresh_job_embedding(job)
    audit.record(
        session, actor_id=actor.id, action="job.updated", entity_type="job", entity_id=job.id
    )
    await session.commit()
    await session.refresh(job)
    return job


async def publish_job(
    session: AsyncSession,
    company_id: uuid.UUID,
    actor: User,
    job_id: uuid.UUID,
    settings: Settings,
) -> Job:
    job = await get_owned_job(session, company_id, job_id, lock=True)
    if job.status not in ("draft", "paused"):
        raise AppError(409, "job_not_publishable", f"A {job.status} job cannot be published.")
    now = _now()
    first_publish = job.published_at is None
    if first_publish and settings.billing_enabled:
        # Phase 5: deduct one posting credit here, in this same transaction.
        raise AppError(503, "billing_unavailable", "Publishing with credits is not available yet.")
    if job.expires_at is None:
        job.expires_at = now + timedelta(days=settings.job_default_duration_days)
    elif job.expires_at <= now:
        raise AppError(409, "invalid_expiry", "Set an expiry date in the future first.")
    job.status = "active"
    if first_publish:
        job.published_at = now
    audit.record(
        session,
        actor_id=actor.id,
        action="job.published",
        entity_type="job",
        entity_id=job.id,
        meta={"first_publish": first_publish},
    )
    await session.commit()
    await session.refresh(job)
    return job


async def _transition(
    session: AsyncSession,
    company_id: uuid.UUID,
    actor: User,
    job_id: uuid.UUID,
    *,
    allowed_from: set[str],
    to: str,
) -> Job:
    job = await get_owned_job(session, company_id, job_id, lock=True)
    if job.status not in allowed_from:
        raise AppError(409, "invalid_job_status", f"A {job.status} job cannot be {to}.")
    job.status = to
    audit.record(
        session, actor_id=actor.id, action=f"job.{to}", entity_type="job", entity_id=job.id
    )
    await session.commit()
    await session.refresh(job)
    return job


async def pause_job(session, company_id, actor, job_id) -> Job:
    return await _transition(
        session, company_id, actor, job_id, allowed_from={"active"}, to="paused"
    )


async def close_job(session, company_id, actor, job_id) -> Job:
    return await _transition(
        session, company_id, actor, job_id, allowed_from={"draft", "active", "paused"}, to="closed"
    )


async def list_company_jobs(
    session: AsyncSession, company_id: uuid.UUID, limit: int, offset: int
) -> tuple[list[tuple[Job, int]], int]:
    counts = (
        select(Application.job_id, func.count().label("n"))
        .where(Application.status != "withdrawn")
        .group_by(Application.job_id)
        .subquery()
    )
    where = [Job.company_id == company_id]
    total = await session.scalar(select(func.count()).select_from(Job).where(*where))
    rows = await session.execute(
        select(Job, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.job_id == Job.id)
        .where(*where)
        .order_by(Job.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return [(job, n) for job, n in rows.all()], total or 0


# ---- Admin ----------------------------------------------------------------------------------


async def remove_job(session: AsyncSession, admin: User, job_id: uuid.UUID, reason: str) -> Job:
    job = await session.get(Job, job_id, with_for_update=True)
    if job is None:
        raise AppError(404, "job_not_found", "Job not found.")
    if job.status == "removed":
        raise AppError(409, "job_already_removed", "This job is already removed.")
    previous = job.status
    job.status = "removed"
    job.removed_reason = reason
    audit.record(
        session,
        actor_id=admin.id,
        action="job.removed",
        entity_type="job",
        entity_id=job.id,
        meta={"reason": reason, "previous_status": previous},
    )
    await session.commit()
    await session.refresh(job)
    return job
