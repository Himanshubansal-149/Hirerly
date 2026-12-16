import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import ORMModel, ShortText, normalise_tags

JobType = Literal["internship", "full_time", "part_time"]
WorkMode = Literal["onsite", "remote", "hybrid"]
ExperienceLevel = Literal["fresher", "0-1", "1-3", "3+"]
PayPeriod = Literal["month", "year"]
JobStatus = Literal["draft", "active", "paused", "closed", "removed"]


class JobIn(BaseModel):
    title: ShortText(150, 3)
    description: str = Field(min_length=30, max_length=10_000)
    required_skills: list[str] = Field(default_factory=list)
    experience_level: ExperienceLevel
    job_type: JobType
    work_mode: WorkMode
    location: ShortText(150) | None = None
    stipend_min: int | None = Field(default=None, ge=0, le=100_000_000)
    stipend_max: int | None = Field(default=None, ge=0, le=100_000_000)
    pay_period: PayPeriod = "month"
    screening_enabled: bool = True
    match_threshold: int = Field(default=60, ge=0, le=100)
    interview_question_count: int = Field(default=6, ge=3, le=10)
    interview_focus: str | None = Field(default=None, max_length=1000)
    expires_at: datetime | None = None

    @field_validator("required_skills")
    @classmethod
    def _skills(cls, v: list[str]) -> list[str]:
        return normalise_tags(v, max_items=30, max_len=50)

    @field_validator("description")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @model_validator(mode="after")
    def _checks(self) -> "JobIn":
        if (
            self.stipend_min is not None
            and self.stipend_max is not None
            and self.stipend_min > self.stipend_max
        ):
            raise ValueError("stipend_min must not exceed stipend_max")
        if self.work_mode != "remote" and not self.location:
            raise ValueError("location is required unless the job is remote")
        if self.expires_at is not None and self.expires_at.tzinfo is None:
            raise ValueError("expires_at must include a timezone")
        return self


class CompanyPublic(ORMModel):
    id: uuid.UUID
    name: str
    website: str | None
    industry: str | None
    size: str | None


class JobPublicOut(ORMModel):
    """What anyone can see about an active job. Screening settings are not public."""

    id: uuid.UUID
    title: str
    description: str
    required_skills: list[str]
    experience_level: str
    job_type: str
    work_mode: str
    location: str | None
    stipend_min: int | None
    stipend_max: int | None
    pay_period: str
    published_at: datetime | None
    expires_at: datetime | None
    company: CompanyPublic


class JobOwnerOut(ORMModel):
    """Everything about a job, for the company that owns it."""

    id: uuid.UUID
    title: str
    description: str
    required_skills: list[str]
    experience_level: str
    job_type: str
    work_mode: str
    location: str | None
    stipend_min: int | None
    stipend_max: int | None
    pay_period: str
    status: str
    screening_enabled: bool
    match_threshold: int
    interview_question_count: int
    interview_focus: str | None
    expires_at: datetime | None
    published_at: datetime | None
    removed_reason: str | None
    created_at: datetime
    updated_at: datetime


class JobOwnerListItem(JobOwnerOut):
    applicant_count: int


class RemoveJobIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
