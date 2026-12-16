"""ORM models (ARCHITECTURE.md Section 5). Phase 1: users, profiles, companies, consents, audit.

Enumerated columns are TEXT with CHECK constraints (easier to evolve than native enums).
Resume text and embeddings are added in Phase 3.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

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
