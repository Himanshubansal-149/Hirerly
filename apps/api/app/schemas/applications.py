import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

CompanySettableStatus = Literal["shortlisted", "rejected", "contacted"]


class StatusIn(BaseModel):
    status: CompanySettableStatus


class StudentApplicationOut(BaseModel):
    """A student's view of their own application."""

    id: uuid.UUID
    status: str
    applied_at: datetime
    status_changed_at: datetime
    job_id: uuid.UUID
    job_title: str
    job_status: str
    company_name: str
    job_type: str
    work_mode: str
    location: str | None


class ApplicantStudent(BaseModel):
    full_name: str
    college_name: str | None
    college_verified: bool
    degree: str | None
    branch: str | None
    graduation_year: int | None
    cgpa: Decimal | None
    skills: list[str]
    projects: list[dict]
    links: dict
    preferred_locations: list[str]
    has_resume: bool
    # Contact details: only filled in once the company has shortlisted the applicant.
    email: str | None
    phone: str | None


class ApplicantOut(BaseModel):
    """A company's view of one applicant to one of its jobs."""

    id: uuid.UUID
    status: str
    match_score: int | None
    match_breakdown: dict
    applied_at: datetime
    status_changed_at: datetime
    contact_visible: bool
    student: ApplicantStudent


class ApplicationStatusOut(BaseModel):
    id: uuid.UUID
    status: str
    status_changed_at: datetime
