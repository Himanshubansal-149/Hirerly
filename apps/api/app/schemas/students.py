import re
import uuid
from datetime import datetime
from decimal import Decimal
from urllib.parse import urlparse

from pydantic import BaseModel, EmailStr, Field, HttpUrl, field_validator

from app.schemas.common import ORMModel, ShortText, normalise_tags

_PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{8,16}[0-9]$")


class Project(BaseModel):
    title: ShortText(100, 1)
    description: str = Field(default="", max_length=1000)
    url: HttpUrl | None = None


class Links(BaseModel):
    github: HttpUrl | None = None
    linkedin: HttpUrl | None = None
    portfolio: HttpUrl | None = None

    @field_validator("github")
    @classmethod
    def _github_domain(cls, v: HttpUrl | None) -> HttpUrl | None:
        if v and (urlparse(str(v)).hostname or "").removeprefix("www.") != "github.com":
            raise ValueError("must be a github.com link")
        return v

    @field_validator("linkedin")
    @classmethod
    def _linkedin_domain(cls, v: HttpUrl | None) -> HttpUrl | None:
        host = (urlparse(str(v)).hostname or "") if v else ""
        if v and not (host == "linkedin.com" or host.endswith(".linkedin.com")):
            raise ValueError("must be a linkedin.com link")
        return v


class StudentProfileIn(BaseModel):
    full_name: ShortText(120, 2)
    phone: str | None = Field(default=None, max_length=20)
    college_name: ShortText(200) | None = None
    college_email: EmailStr | None = None
    degree: ShortText(100) | None = None
    branch: ShortText(100) | None = None
    graduation_year: int | None = Field(default=None, ge=1990, le=2100)
    cgpa: Decimal | None = Field(default=None, ge=0, le=10, max_digits=4, decimal_places=2)
    skills: list[str] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list, max_length=10)
    links: Links = Field(default_factory=Links)
    preferred_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip()
        if not _PHONE_RE.match(v):
            raise ValueError("enter a valid phone number, e.g. +91 98765 43210")
        return v

    @field_validator("skills")
    @classmethod
    def _skills(cls, v: list[str]) -> list[str]:
        return normalise_tags(v, max_items=50, max_len=50)

    @field_validator("preferred_roles", "preferred_locations")
    @classmethod
    def _prefs(cls, v: list[str]) -> list[str]:
        return normalise_tags(v, max_items=10, max_len=80)

    @field_validator("college_email")
    @classmethod
    def _lower_email(cls, v: str | None) -> str | None:
        return v.lower() if v else v


class StudentProfileOut(ORMModel):
    id: uuid.UUID
    full_name: str
    phone: str | None
    college_name: str | None
    college_email: str | None
    college_verified: bool
    degree: str | None
    branch: str | None
    graduation_year: int | None
    cgpa: Decimal | None
    skills: list[str]
    projects: list[dict]
    links: dict
    preferred_roles: list[str]
    preferred_locations: list[str]
    resume_filename: str | None
    resume_uploaded_at: datetime | None
    profile_completeness: int
    # Phase 3: AI reading of the resume. Shown as suggestions; the student decides what to keep.
    resume_parse_status: str | None = None
    resume_parsed: dict | None = None


class SignedUrlOut(BaseModel):
    url: str
    expires_in: int
