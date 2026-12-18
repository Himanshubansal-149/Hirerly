"""ORM models (ARCHITECTURE.md Section 5). Phase 1: users, profiles, companies, consents, audit.

Enumerated columns are TEXT with CHECK constraints (easier to evolve than native enums).
Resume text and embeddings are added in Phase 3.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampedUUIDMixin
from app.providers.embeddings import EMBEDDING_DIM

USER_ROLES = ("student", "company", "admin")
USER_STATUSES = ("active", "suspended")
COMPANY_STATUSES = ("pending", "approved", "rejected", "suspended")
MEMBER_ROLES = ("owner", "recruiter")
CONSENT_TYPES = ("terms", "privacy", "ai_interview")


def _check_in(column: str, values: tuple[str, ...], name: str) -> CheckConstraint:
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=name)


class User(TimestampedUUIDMixin, Base):
    """Mirrors a Supabase Auth user. `id` is the Supabase user id (JWT `sub`)."""

    __tablename__ = "users"
    __table_args__ = (
        _check_in("role", USER_ROLES, "users_role_check"),
        _check_in("status", USER_STATUSES, "users_status_check"),
        Index("users_email_key", text("lower(email)"), unique=True),
    )

    email: Mapped[str] = mapped_column(String(320), nullable=False)
    # NULL until the user chooses student or company during onboarding.
    role: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active")
    email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")

    student_profile: Mapped["StudentProfile | None"] = relationship(back_populates="user")


class StudentProfile(TimestampedUUIDMixin, Base):
    __tablename__ = "student_profiles"
    __table_args__ = (
        CheckConstraint(
            "graduation_year IS NULL OR graduation_year BETWEEN 1990 AND 2100",
            name="student_profiles_graduation_year_check",
        ),
        CheckConstraint(
            "cgpa IS NULL OR (cgpa >= 0 AND cgpa <= 10)", name="student_profiles_cgpa_check"
        ),
        CheckConstraint(
            "profile_completeness BETWEEN 0 AND 100",
            name="student_profiles_completeness_check",
        ),
        Index("student_profiles_skills_gin", "skills", postgresql_using="gin"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(20))
    college_name: Mapped[str | None] = mapped_column(String(200))
    college_email: Mapped[str | None] = mapped_column(String(320))
    college_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    degree: Mapped[str | None] = mapped_column(String(100))
    branch: Mapped[str | None] = mapped_column(String(100))
    graduation_year: Mapped[int | None] = mapped_column(Integer)
    cgpa: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    skills: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'")
    )
    projects: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    links: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    resume_path: Mapped[str | None] = mapped_column(String(500))
    resume_filename: Mapped[str | None] = mapped_column(String(255))
    resume_uploaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    preferred_roles: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'")
    )
    preferred_locations: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'")
    )
    profile_completeness: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    # Phase 3: text extracted from the resume PDF, the AI-parsed structure, and its embedding.
    resume_text: Mapped[str | None] = mapped_column(Text)
    resume_parsed: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # pending | done | failed | no_text (scanned PDF without a text layer)
    resume_parse_status: Mapped[str | None] = mapped_column(String(20))
    resume_embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))

    user: Mapped[User] = relationship(back_populates="student_profile")


class Company(TimestampedUUIDMixin, Base):
    __tablename__ = "companies"
    __table_args__ = (
        _check_in("status", COMPANY_STATUSES, "companies_status_check"),
        Index("companies_status_created_idx", "status", "created_at"),
    )

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    website: Mapped[str | None] = mapped_column(String(300))
    industry: Mapped[str | None] = mapped_column(String(100))
    size: Mapped[str | None] = mapped_column(String(20))
    description: Mapped[str | None] = mapped_column(Text)
    gst_number: Mapped[str | None] = mapped_column(String(15))
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="pending")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)

    members: Mapped[list["CompanyMember"]] = relationship(back_populates="company")


class CompanyMember(TimestampedUUIDMixin, Base):
    __tablename__ = "company_members"
    __table_args__ = (
        _check_in("member_role", MEMBER_ROLES, "company_members_role_check"),
        # One company per user for now.
        UniqueConstraint("user_id", name="company_members_user_key"),
        Index("company_members_company_idx", "company_id"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    member_role: Mapped[str] = mapped_column(String(20), nullable=False)

    company: Mapped[Company] = relationship(back_populates="members")


class Consent(TimestampedUUIDMixin, Base):
    __tablename__ = "consents"
    __table_args__ = (
        _check_in("type", CONSENT_TYPES, "consents_type_check"),
        UniqueConstraint("user_id", "type", "version", name="consents_user_type_version_key"),
        Index("consents_user_idx", "user_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(30), nullable=False)
    version: Mapped[str] = mapped_column(String(30), nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    ip_address: Mapped[str | None] = mapped_column(INET)


class AuditLog(TimestampedUUIDMixin, Base):
    __tablename__ = "audit_log"
    __table_args__ = (Index("audit_log_entity_idx", "entity_type", "entity_id"),)

    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    # "metadata" is reserved by SQLAlchemy's declarative API, so the attribute is renamed.
    meta: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


# ---- Phase 2: jobs and applications ---------------------------------------------------------

JOB_TYPES = ("internship", "full_time", "part_time")
WORK_MODES = ("onsite", "remote", "hybrid")
JOB_STATUSES = ("draft", "active", "paused", "closed", "removed")
EXPERIENCE_LEVELS = ("fresher", "0-1", "1-3", "3+")
PAY_PERIODS = ("month", "year")
APPLICATION_STATUSES = (
    "applied",
    "interview_pending",
    "interview_completed",
    "shortlisted",
    "rejected",
    "contacted",
    "withdrawn",
)


class Job(TimestampedUUIDMixin, Base):
    """A job or internship posting. The job embedding is added in Phase 3."""

    __tablename__ = "jobs"
    __table_args__ = (
        _check_in("job_type", JOB_TYPES, "jobs_job_type_check"),
        _check_in("work_mode", WORK_MODES, "jobs_work_mode_check"),
        _check_in("status", JOB_STATUSES, "jobs_status_check"),
        _check_in("experience_level", EXPERIENCE_LEVELS, "jobs_experience_level_check"),
        _check_in("pay_period", PAY_PERIODS, "jobs_pay_period_check"),
        CheckConstraint(
            "stipend_min IS NULL OR stipend_max IS NULL OR stipend_min <= stipend_max",
            name="jobs_stipend_range_check",
        ),
        CheckConstraint("match_threshold BETWEEN 0 AND 100", name="jobs_match_threshold_check"),
        CheckConstraint(
            "interview_question_count BETWEEN 3 AND 10", name="jobs_question_count_check"
        ),
        Index("jobs_status_published_idx", "status", "published_at"),
        Index("jobs_company_idx", "company_id"),
        Index("jobs_required_skills_gin", "required_skills", postgresql_using="gin"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    required_skills: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'")
    )
    experience_level: Mapped[str] = mapped_column(String(20), nullable=False)
    job_type: Mapped[str] = mapped_column(String(20), nullable=False)
    work_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    location: Mapped[str | None] = mapped_column(String(150))
    stipend_min: Mapped[int | None] = mapped_column(Integer)
    stipend_max: Mapped[int | None] = mapped_column(Integer)
    pay_period: Mapped[str] = mapped_column(String(10), nullable=False, server_default="month")
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="draft")
    screening_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    match_threshold: Mapped[int] = mapped_column(Integer, nullable=False, server_default="60")
    interview_question_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="6"
    )
    interview_focus: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    removed_reason: Mapped[str | None] = mapped_column(Text)
    job_embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))

    company: Mapped[Company] = relationship()


class Application(TimestampedUUIDMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (
        _check_in("status", APPLICATION_STATUSES, "applications_status_check"),
        UniqueConstraint("job_id", "student_id", name="applications_job_student_key"),
        CheckConstraint(
            "match_score IS NULL OR match_score BETWEEN 0 AND 100",
            name="applications_match_score_check",
        ),
        Index("applications_job_match_idx", "job_id", "match_score"),
        Index("applications_student_idx", "student_id"),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
    )
    # The student's user id (users.id); their profile is joined via student_profiles.user_id.
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    # Computed in Phase 3 (matching). NULL until then.
    match_score: Mapped[int | None] = mapped_column(Integer)
    match_breakdown: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    status: Mapped[str] = mapped_column(String(30), nullable=False, server_default="applied")
    status_changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    job: Mapped[Job] = relationship()


# ---- Phase 3: AI interviews -----------------------------------------------------------------

INTERVIEW_STATUSES = ("invited", "in_progress", "completed", "expired", "flagged")
MESSAGE_ROLES = ("interviewer", "candidate")
RECOMMENDATIONS = ("strong_yes", "yes", "maybe", "no")
SCORING_STATUSES = ("pending", "done", "needs_review")
JOB_RUN_STATUSES = ("queued", "running", "done", "failed")


class Interview(TimestampedUUIDMixin, Base):
    """One AI screening interview per application (one attempt)."""

    __tablename__ = "interviews"
    __table_args__ = (
        _check_in("status", INTERVIEW_STATUSES, "interviews_status_check"),
        _check_in("scoring_status", SCORING_STATUSES, "interviews_scoring_status_check"),
        UniqueConstraint("application_id", name="interviews_application_key"),
        Index("interviews_status_idx", "status", "invite_expires_at"),
        Index("interviews_started_idx", "started_at"),
    )

    application_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("applications.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="invited")
    # The invitation must be started before this time.
    invite_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Time limit: answers after this moment end the interview.
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    question_plan: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    current_index: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    model_used: Mapped[str | None] = mapped_column(String(100))
    total_input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    total_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    cost_estimate_inr: Mapped[Decimal] = mapped_column(
        Numeric(12, 4), nullable=False, server_default="0"
    )
    consent_version: Mapped[str | None] = mapped_column(String(30))
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Counters from the browser: tab switches, focus loss, paste events.
    integrity_events: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    # finished | time_limit
    end_reason: Mapped[str | None] = mapped_column(String(20))
    scoring_status: Mapped[str | None] = mapped_column(String(20))

    application: Mapped["Application"] = relationship()


class InterviewMessage(TimestampedUUIDMixin, Base):
    __tablename__ = "interview_messages"
    __table_args__ = (
        _check_in("role", MESSAGE_ROLES, "interview_messages_role_check"),
        UniqueConstraint("interview_id", "sequence", name="interview_messages_sequence_key"),
    )

    interview_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("interviews.id", ondelete="CASCADE"), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # interviewer: question_index, is_followup. candidate: time_taken_ms, paste_count, ...
    meta: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )


class Scorecard(TimestampedUUIDMixin, Base):
    __tablename__ = "scorecards"
    __table_args__ = (
        _check_in("recommendation", RECOMMENDATIONS, "scorecards_recommendation_check"),
        CheckConstraint("overall_score BETWEEN 0 AND 100", name="scorecards_overall_check"),
        UniqueConstraint("interview_id", name="scorecards_interview_key"),
    )

    interview_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("interviews.id", ondelete="CASCADE"), nullable=False
    )
    overall_score: Mapped[int] = mapped_column(Integer, nullable=False)
    dimension_scores: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    strengths: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    concerns: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[str] = mapped_column(String(20), nullable=False)
    integrity_flags: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    rubric_version: Mapped[str] = mapped_column(String(30), nullable=False)
    model_used: Mapped[str | None] = mapped_column(String(100))
    reviewed_by_human: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")


class BackgroundJob(TimestampedUUIDMixin, Base):
    """Postgres-backed job queue (no Redis). See app/workers/runner.py."""

    __tablename__ = "background_jobs"
    __table_args__ = (
        _check_in("status", JOB_RUN_STATUSES, "background_jobs_status_check"),
        Index("background_jobs_ready_idx", "status", "run_at"),
    )

    type: Mapped[str] = mapped_column(String(50), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="queued")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="8")
    run_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)


class AIUsage(TimestampedUUIDMixin, Base):
    """One row per LLM call: tokens and estimated cost. Drives the daily spend cap."""

    __tablename__ = "ai_usage"
    __table_args__ = (Index("ai_usage_created_idx", "created_at"),)

    purpose: Mapped[str] = mapped_column(String(30), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    cost_inr: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    ok: Mapped[bool] = mapped_column(Boolean, nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(50))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
