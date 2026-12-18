"""Student profiles and resume files."""

import re
import uuid
from datetime import UTC, datetime

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import StudentProfile, User
from app.db.session import get_sessionmaker
from app.providers.llm import LLMInvalidOutput, get_llm
from app.providers.storage import StorageClient, StorageError
from app.schemas.students import StudentProfileIn
from app.services import ai_budget, audit, queue, resume_parser
from app.services.emails import is_academic_email
from app.services.embedding_sync import refresh_profile_embedding
from app.services.users import PROFILE_CONSENTS, claim_role, require_consents

# Weights add up to 100.
_COMPLETENESS_WEIGHTS = {
    "full_name": 10,
    "phone": 5,
    "college_name": 10,
    "degree": 5,
    "branch": 5,
    "graduation_year": 10,
    "skills": 15,
    "projects": 10,
    "links": 5,
    "resume": 20,
    "preferred_roles": 5,
}
MIN_SKILLS_FOR_CREDIT = 3


def profile_completeness(p: StudentProfile) -> int:
    links = p.links or {}
    filled = {
        "full_name": bool(p.full_name),
        "phone": bool(p.phone),
        "college_name": bool(p.college_name),
        "degree": bool(p.degree),
        "branch": bool(p.branch),
        "graduation_year": p.graduation_year is not None,
        "skills": len(p.skills or []) >= MIN_SKILLS_FOR_CREDIT,
        "projects": len(p.projects or []) >= 1,
        "links": bool(links.get("github") or links.get("linkedin")),
        "resume": bool(p.resume_path),
        "preferred_roles": len(p.preferred_roles or []) >= 1,
    }
    return sum(w for k, w in _COMPLETENESS_WEIGHTS.items() if filled[k])


async def get_profile(session: AsyncSession, user_id: uuid.UUID) -> StudentProfile | None:
    return await session.scalar(select(StudentProfile).where(StudentProfile.user_id == user_id))


def _college_verification(account_email: str, email_verified: bool, college_email: str | None):
    """A student is college-verified when their confirmed sign-in email is an academic address.

    A separately typed college email is stored but not verified until we can send it a
    confirmation link (Phase 4).
    """
    if email_verified and is_academic_email(account_email):
        return account_email, True
    return college_email, False


async def upsert_profile(
    session: AsyncSession, user: User, data: StudentProfileIn
) -> StudentProfile:
    await require_consents(session, user.id, PROFILE_CONSENTS)
    claim_role(user, "student")

    profile = await get_profile(session, user.id)
    if profile is None:
        profile = StudentProfile(user_id=user.id)
        session.add(profile)

    values = data.model_dump(mode="json")
    values["cgpa"] = data.cgpa  # keep Decimal, not str
    values["college_email"], values["college_verified"] = _college_verification(
        user.email, user.email_verified, data.college_email
    )
    for key, value in values.items():
        setattr(profile, key, value)
    profile.profile_completeness = profile_completeness(profile)
    await refresh_profile_embedding(profile)
    await session.commit()
    await session.refresh(profile)
    return profile


# ---- Resume files ---------------------------------------------------------------------------

# Tokens that make a PDF able to run code or carry other files. A cheap first line of defence,
# not a malware scanner: compressed object streams can still hide these.
_DANGEROUS_PDF_TOKENS = (b"/JavaScript", b"/JS", b"/Launch", b"/EmbeddedFile", b"/RichMedia")
# Match a token only as a whole PDF name (the next byte is not a letter), so "/JSON" is fine.
_DANGEROUS_PDF_RE = re.compile(
    rb"(?:" + b"|".join(re.escape(t) for t in _DANGEROUS_PDF_TOKENS) + rb")(?![A-Za-z])"
)
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._ -]+")


def validate_resume(data: bytes, content_type: str | None, max_bytes: int) -> None:
    if not data:
        raise AppError(400, "empty_file", "The file is empty.")
    if len(data) > max_bytes:
        raise AppError(
            413, "file_too_large", f"Resume must be at most {max_bytes // (1024 * 1024)} MB."
        )
    if content_type not in ("application/pdf", "application/x-pdf"):
        raise AppError(415, "not_a_pdf", "Resume must be a PDF file.")
    if not data[:1024].lstrip().startswith(b"%PDF-"):
        raise AppError(415, "not_a_pdf", "This file is not a valid PDF.")
    if b"/Encrypt" in data:
        raise AppError(400, "pdf_encrypted", "Password-protected PDFs are not supported.")
    if _DANGEROUS_PDF_RE.search(data):
        raise AppError(
            400,
            "pdf_not_allowed",
            "This PDF contains scripts or attachments. Please export a plain PDF.",
        )


def safe_filename(name: str | None) -> str:
    base = (name or "resume.pdf").replace("\\", "/").rsplit("/", 1)[-1]
    base = _SAFE_NAME_RE.sub("", base).strip() or "resume.pdf"
    if not base.lower().endswith(".pdf"):
        base += ".pdf"
    return base[-120:]


async def store_resume(
    session: AsyncSession,
    storage: StorageClient,
    bucket: str,
    user: User,
    data: bytes,
    filename: str | None,
) -> StudentProfile:
    profile = await get_profile(session, user.id)
    if profile is None:
        raise AppError(409, "profile_required", "Create your profile before uploading a resume.")

    old_path = profile.resume_path
    # The path starts with the user id so files are easy to find and delete per user.
    new_path = f"{user.id}/{uuid.uuid4()}.pdf"
    try:
        await storage.upload(bucket, new_path, data, "application/pdf")
    except StorageError as exc:
        raise AppError(502, "storage_unavailable", "Upload failed. Please try again.") from exc

    profile.resume_path = new_path
    profile.resume_filename = safe_filename(filename)
    profile.resume_uploaded_at = datetime.now(UTC)
    profile.profile_completeness = profile_completeness(profile)

    # Phase 3: text + embedding now (local, fast); AI parsing in the background.
    text = await run_in_threadpool(resume_parser.extract_text, data)
    profile.resume_text = text or None
    profile.resume_parsed = None
    profile.resume_parse_status = "pending" if text else "no_text"
    await refresh_profile_embedding(profile)
    if text:
        queue.enqueue(session, queue.JOB_PARSE_RESUME, {"profile_id": str(profile.id)})
    audit.record(
        session,
        actor_id=user.id,
        action="resume.uploaded",
        entity_type="student_profile",
        entity_id=profile.id,
        meta={"size_bytes": len(data)},
    )
    await session.commit()
    await session.refresh(profile)

    if old_path:
        try:
            await storage.delete(bucket, old_path)
        except StorageError:
            # The new resume is saved; a leftover old file is harmless and can be cleaned later.
            pass
    return profile


# ---- Resume parsing (background job) --------------------------------------------------------


async def parse_resume_job(payload: dict) -> None:
    async with get_sessionmaker()() as session:
        await parse_resume(session, uuid.UUID(payload["profile_id"]))


async def parse_resume(session: AsyncSession, profile_id: uuid.UUID) -> None:
    """One LLM call (retried once if the output is invalid). Rate limits propagate so the
    worker retries later; the student's profile is never changed automatically."""
    settings = get_settings()
    profile = await session.get(StudentProfile, profile_id, with_for_update=True)
    if profile is None or not profile.resume_text or profile.resume_parse_status != "pending":
        return
    system, user = resume_parser.build_prompt(profile.resume_text)
    for _attempt in range(2):
        try:
            result, _cost = await ai_budget.call_llm(
                session,
                get_llm(),
                settings,
                purpose="resume_parse",
                model=settings.llm_resume_model,
                system=system,
                user=user,
                max_tokens=2500,
                entity_type="student_profile",
                entity_id=profile.id,
            )
            parsed = resume_parser.validate(result.data)
        except (LLMInvalidOutput, ValueError):
            continue
        profile.resume_parsed = parsed.model_dump()
        profile.resume_parse_status = "done"
        await refresh_profile_embedding(profile)  # parsed skills sharpen the embedding
        await session.commit()
        return
    profile.resume_parse_status = "failed"
    await session.commit()
