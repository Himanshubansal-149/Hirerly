"""FastAPI dependencies for authentication and role checks.

Every protected route depends on one of: get_current_user, require_student, require_admin,
require_company_member, require_approved_company.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import InvalidTokenError, TokenClaims, TokenVerifier, get_token_verifier
from app.db.models import Company, CompanyMember, User
from app.db.session import get_session
from app.providers.auth import AuthProvider, get_auth_provider
from app.services.companies import get_membership
from app.services.users import sync_user

_bearer = HTTPBearer(auto_error=False)

SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


async def get_claims(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    verifier: Annotated[TokenVerifier, Depends(get_token_verifier)],
) -> TokenClaims:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise AppError(401, "not_authenticated", "Please sign in.")
    try:
        return await run_in_threadpool(verifier.verify, creds.credentials)
    except InvalidTokenError as exc:
        raise AppError(
            401, "invalid_token", "Your session is invalid or has expired. Please sign in again."
        ) from exc


async def get_current_user(
    claims: Annotated[TokenClaims, Depends(get_claims)],
    session: SessionDep,
    auth: Annotated[AuthProvider, Depends(get_auth_provider)],
    settings: SettingsDep,
) -> User:
    user = await sync_user(session, claims, auth, settings.admin_email)
    if user.status != "active":
        raise AppError(403, "account_suspended", "This account has been suspended.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def _require_role(role: str):
    async def dep(user: CurrentUser) -> User:
        if user.role != role:
            raise AppError(403, "forbidden", "You do not have access to this.")
        return user

    return dep


require_student = _require_role("student")
require_admin = _require_role("admin")
AdminUser = Annotated[User, Depends(require_admin)]


@dataclass
class CompanyContext:
    user: User
    member: CompanyMember
    company: Company


async def require_company_member(user: CurrentUser, session: SessionDep) -> CompanyContext:
    if user.role != "company":
        raise AppError(403, "forbidden", "You do not have access to this.")
    membership = await get_membership(session, user.id)
    if membership is None:
        raise AppError(404, "company_not_found", "You have not registered a company yet.")
    member, company = membership
    if company.status == "suspended":
        raise AppError(403, "company_suspended", "This company account is suspended.")
    return CompanyContext(user=user, member=member, company=company)


async def require_approved_company(
    ctx: Annotated[CompanyContext, Depends(require_company_member)],
) -> CompanyContext:
    """Use on every company feature (posting jobs, viewing applicants, billing)."""
    if ctx.company.status != "approved":
        raise AppError(
            403,
            "company_not_approved",
            "Your company is awaiting approval. You can use this once an admin approves it.",
            {"status": ctx.company.status},
        )
    return ctx
