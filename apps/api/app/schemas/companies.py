import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, field_validator

from app.schemas.common import ORMModel, ShortText

# Indian GSTIN: 2-digit state code, 10-char PAN, entity digit, 'Z', checksum character.
_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")

CompanySize = Literal["1-10", "11-50", "51-200", "201-1000", "1000+"]


class CompanyIn(BaseModel):
    name: ShortText(200, 2)
    website: HttpUrl
    industry: ShortText(100) | None = None
    size: CompanySize | None = None
    description: str | None = Field(default=None, max_length=3000)
    gst_number: str | None = None

    @field_validator("gst_number")
    @classmethod
    def _gst(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        v = v.strip().upper()
        if not _GSTIN_RE.match(v):
            raise ValueError("not a valid 15-character GSTIN")
        return v


class CompanyOut(ORMModel):
    id: uuid.UUID
    name: str
    website: str | None
    industry: str | None
    size: str | None
    description: str | None
    gst_number: str | None
    status: str
    rejection_reason: str | None
    approved_at: datetime | None
    created_at: datetime


class AdminCompanyOut(CompanyOut):
    owner_email: str | None
    # Signals to help the admin spot fake companies. Not proof of anything.
    owner_uses_free_email: bool
    owner_email_matches_website: bool


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
