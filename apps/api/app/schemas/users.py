import uuid
from typing import Literal

from pydantic import BaseModel, Field

ConsentType = Literal["terms", "privacy", "ai_interview"]


class ConsentIn(BaseModel):
    type: ConsentType
    # The version of the document the user saw; must match the current version.
    version: str = Field(max_length=30)


class ConsentsIn(BaseModel):
    consents: list[ConsentIn] = Field(min_length=1, max_length=3)


class CompanySummary(BaseModel):
    id: uuid.UUID
    name: str
    status: str
    rejection_reason: str | None


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str | None
    status: str
    email_verified: bool
    # Current document versions, and whether this user has accepted each of them.
    consent_versions: dict[str, str]
    consents_accepted: dict[str, bool]
    has_student_profile: bool
    company: CompanySummary | None
