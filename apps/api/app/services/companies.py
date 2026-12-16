"""Company signup and admin approval."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.models import Company, CompanyMember, User
from app.schemas.companies import AdminCompanyOut, CompanyIn, CompanyOut
from app.services import audit
from app.services.emails import email_matches_website, is_free_email
from app.services.users import PROFILE_CONSENTS, claim_role, require_consents


async def get_membership(
    session: AsyncSession, user_id: uuid.UUID
) -> tuple[CompanyMember, Company] | None:
    row = await session.execute(
        select(CompanyMember, Company)
        .join(Company, Company.id == CompanyMember.company_id)
        .where(CompanyMember.user_id == user_id)
    )
    found = row.first()
    return (found[0], found[1]) if found else None


def _apply(company: Company, data: CompanyIn) -> None:
    values = data.model_dump(mode="json")
    for key, value in values.items():
        setattr(company, key, value)


async def create_company(session: AsyncSession, user: User, data: CompanyIn) -> Company:
    await require_consents(session, user.id, PROFILE_CONSENTS)
    if await get_membership(session, user.id):
        raise AppError(409, "company_exists", "You have already registered a company.")
    claim_role(user, "company")

    company = Company(status="pending", created_by=user.id)
    _apply(company, data)
    session.add(company)
    await session.flush()
    session.add(CompanyMember(company_id=company.id, user_id=user.id, member_role="owner"))
    audit.record(
        session,
        actor_id=user.id,
        action="company.registered",
        entity_type="company",
        entity_id=company.id,
    )
    await session.commit()
    await session.refresh(company)
    return company


async def update_company(session: AsyncSession, user: User, data: CompanyIn) -> Company:
    membership = await get_membership(session, user.id)
    if membership is None:
        raise AppError(404, "company_not_found", "You have not registered a company yet.")
    member, company = membership
    if member.member_role != "owner":
        raise AppError(403, "forbidden", "Only the company owner can edit the company profile.")
    if company.status == "suspended":
        raise AppError(403, "company_suspended", "This company account is suspended.")

    _apply(company, data)
    meta = {}
    if company.status == "rejected":
        # Editing a rejected company re-submits it for review.
        company.status = "pending"
        company.rejection_reason = None
        meta["resubmitted"] = True
    audit.record(
        session,
        actor_id=user.id,
        action="company.updated",
        entity_type="company",
        entity_id=company.id,
        meta=meta,
    )
    await session.commit()
    await session.refresh(company)
    return company


# ---- Admin ----------------------------------------------------------------------------------


async def list_companies(
    session: AsyncSession, status: str | None, limit: int, offset: int
) -> tuple[list[AdminCompanyOut], int]:
    owner = (
        select(CompanyMember.company_id, User.email)
        .join(User, User.id == CompanyMember.user_id)
        .where(CompanyMember.member_role == "owner")
        .subquery()
    )
    where = [Company.status == status] if status else []
    total = await session.scalar(select(func.count()).select_from(Company).where(*where))
    rows = await session.execute(
        select(Company, owner.c.email)
        .outerjoin(owner, owner.c.company_id == Company.id)
        .where(*where)
        .order_by(Company.created_at.asc())
        .limit(limit)
        .offset(offset)
    )
    items = []
    for company, email in rows.all():
        base = CompanyOut.model_validate(company).model_dump()
        items.append(
            AdminCompanyOut(
                **base,
                owner_email=email,
                owner_uses_free_email=bool(email) and is_free_email(email),
                owner_email_matches_website=bool(email)
                and email_matches_website(email, company.website),
            )
        )
    return items, total or 0


async def _get_for_review(session: AsyncSession, company_id: uuid.UUID) -> Company:
    company = await session.get(Company, company_id, with_for_update=True)
    if company is None:
        raise AppError(404, "company_not_found", "Company not found.")
    if company.status != "pending":
        raise AppError(
            409,
            "company_not_pending",
            f"Only pending companies can be reviewed ({company.status}).",
        )
    return company


async def approve_company(session: AsyncSession, admin: User, company_id: uuid.UUID) -> Company:
    company = await _get_for_review(session, company_id)
    company.status = "approved"
    company.approved_by = admin.id
    company.approved_at = datetime.now(UTC)
    company.rejection_reason = None
    audit.record(
        session,
        actor_id=admin.id,
        action="company.approved",
        entity_type="company",
        entity_id=company.id,
    )
    await session.commit()
    await session.refresh(company)
    return company


async def reject_company(
    session: AsyncSession, admin: User, company_id: uuid.UUID, reason: str
) -> Company:
    company = await _get_for_review(session, company_id)
    company.status = "rejected"
    company.rejection_reason = reason
    audit.record(
        session,
        actor_id=admin.id,
        action="company.rejected",
        entity_type="company",
        entity_id=company.id,
        meta={"reason": reason},
    )
    await session.commit()
    await session.refresh(company)
    return company
