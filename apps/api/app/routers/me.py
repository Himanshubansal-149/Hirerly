from fastapi import APIRouter, Request

from app.core.deps import CurrentUser, SessionDep
from app.core.rate_limit import client_ip, enforce
from app.schemas.users import CompanySummary, ConsentsIn, MeOut
from app.services import users as users_service
from app.services.companies import get_membership
from app.services.students import get_profile

router = APIRouter(tags=["me"])


@router.get("/me", response_model=MeOut)
async def get_me(user: CurrentUser, session: SessionDep) -> MeOut:
    membership = await get_membership(session, user.id)
    company = None
    if membership:
        c = membership[1]
        company = CompanySummary(
            id=c.id, name=c.name, status=c.status, rejection_reason=c.rejection_reason
        )
    return MeOut(
        id=user.id,
        email=user.email,
        role=user.role,
        status=user.status,
        email_verified=user.email_verified,
        consent_versions=users_service.CURRENT_CONSENT_VERSIONS,
        consents_accepted=await users_service.accepted_consents(session, user.id),
        has_student_profile=await get_profile(session, user.id) is not None,
        company=company,
    )


@router.post("/consents", status_code=204)
async def accept_consents(
    body: ConsentsIn, request: Request, user: CurrentUser, session: SessionDep
) -> None:
    enforce(request, "consents", str(user.id), limit=30, window_seconds=3600)
    await users_service.record_consents(
        session, user.id, [(c.type, c.version) for c in body.consents], client_ip(request)
    )
