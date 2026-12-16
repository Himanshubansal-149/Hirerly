"""User provisioning, roles and consents."""

import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import TokenClaims
from app.db.models import Consent, User
from app.providers.auth import AuthProvider
from app.services import audit

# Bump a version when the document text changes; users are asked to accept again.
# The web app shows these documents at /terms, /privacy and /ai-interview-notice.
CURRENT_CONSENT_VERSIONS: dict[str, str] = {
    "terms": "2026-12-16",
    "privacy": "2026-12-16",
    "ai_interview": "2026-12-16",
}
# Needed before creating a student profile or a company.
PROFILE_CONSENTS = ("terms", "privacy")


def _is_admin_email(email: str, admin_email: str) -> bool:
    return bool(admin_email) and email.lower() == admin_email.strip().lower()


async def sync_user(
    session: AsyncSession, claims: TokenClaims, auth: AuthProvider, admin_email: str
) -> User:
    """Return our users row for a verified token, creating or updating it as needed.

    The first time we see a user we ask Supabase whether their email is confirmed. The account
    whose confirmed email equals ADMIN_EMAIL is made an admin; nobody else can become one here.
    """
    user = await session.get(User, claims.sub)
    if user is None:
        verified = await auth.is_email_confirmed(claims.token)
        role = "admin" if verified and _is_admin_email(claims.email, admin_email) else None
        await session.execute(
            insert(User)
            .values(id=claims.sub, email=claims.email, email_verified=verified, role=role)
            .on_conflict_do_nothing(index_elements=[User.id])
        )
        if role == "admin":
            audit.record(
                session,
                actor_id=claims.sub,
                action="admin.bootstrapped",
                entity_type="user",
                entity_id=claims.sub,
            )
        await session.commit()
        user = await session.get(User, claims.sub)
        assert user is not None
        return user

    changed = False
    if user.email != claims.email:
        user.email = claims.email
        changed = True
    if not user.email_verified and await auth.is_email_confirmed(claims.token):
        user.email_verified = True
        changed = True
    if user.role is None and user.email_verified and _is_admin_email(user.email, admin_email):
        user.role = "admin"
        audit.record(
            session,
            actor_id=user.id,
            action="admin.bootstrapped",
            entity_type="user",
            entity_id=user.id,
        )
        changed = True
    if changed:
        await session.commit()
    return user


async def accepted_consents(session: AsyncSession, user_id: uuid.UUID) -> dict[str, bool]:
    rows = await session.execute(
        select(Consent.type, Consent.version).where(Consent.user_id == user_id)
    )
    accepted = {(t, v) for t, v in rows.all()}
    return {t: (t, v) in accepted for t, v in CURRENT_CONSENT_VERSIONS.items()}


async def record_consents(
    session: AsyncSession, user_id: uuid.UUID, items: list[tuple[str, str]], ip: str | None
) -> None:
    for ctype, version in items:
        current = CURRENT_CONSENT_VERSIONS[ctype]
        if version != current:
            raise AppError(
                409,
                "consent_version_mismatch",
                f"The {ctype} document has changed. Please review the latest version.",
                {"type": ctype, "current_version": current},
            )
    for ctype, version in items:
        await session.execute(
            insert(Consent)
            .values(user_id=user_id, type=ctype, version=version, ip_address=ip)
            .on_conflict_do_nothing(constraint="consents_user_type_version_key")
        )
    await session.commit()


async def require_consents(
    session: AsyncSession, user_id: uuid.UUID, types: tuple[str, ...]
) -> None:
    accepted = await accepted_consents(session, user_id)
    missing = [t for t in types if not accepted.get(t)]
    if missing:
        raise AppError(
            403,
            "consent_required",
            "Please accept the Terms of Service and Privacy Policy first.",
            {"missing": missing},
        )


def claim_role(user: User, role: str) -> None:
    """Give a user without a role the requested role. Roles never change after that."""
    if user.role is None:
        user.role = role
    elif user.role != role:
        raise AppError(
            409,
            "role_conflict",
            f"This account is already registered as a {user.role}. "
            "Use a different account for this.",
        )
