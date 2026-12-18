import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.services.interview_engine import MAX_ANSWER_CHARS


class StartIn(BaseModel):
    # Version of the AI Interview Notice the student accepted just now.
    consent_version: str = Field(max_length=30)


class AnswerIn(BaseModel):
    question_sequence: int = Field(ge=1)
    answer: str = Field(min_length=1, max_length=MAX_ANSWER_CHARS)
    time_taken_ms: int = Field(default=0, ge=0, le=24 * 3600 * 1000)
    paste_count: int = Field(default=0, ge=0, le=10_000)
    pasted_chars: int = Field(default=0, ge=0, le=1_000_000)

    @field_validator("answer")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("answer cannot be empty")
        return v


class EventIn(BaseModel):
    type: Literal["tab_hidden", "focus_lost", "paste", "copy"]


class CurrentQuestion(BaseModel):
    sequence: int
    text: str
    number: int
    is_followup: bool


class InterviewStateOut(BaseModel):
    id: uuid.UUID
    status: str
    job_title: str
    company_name: str
    question_count: int
    current_question: CurrentQuestion | None
    invite_expires_at: datetime
    started_at: datetime | None
    deadline: datetime | None
    completed_at: datetime | None
    time_limit_minutes: int
    max_answer_chars: int
    consent_version: str


class ScorecardOut(BaseModel):
    overall_score: int
    recommendation: str
    dimension_scores: dict
    strengths: list[str]
    concerns: list[str]
    summary: str
    integrity_flags: list[dict]
    rubric_version: str


class TranscriptLine(BaseModel):
    role: str
    content: str
    is_followup: bool


class CompanyInterviewOut(BaseModel):
    interview_id: uuid.UUID
    application_id: uuid.UUID
    status: str
    scoring_status: str | None
    end_reason: str | None
    started_at: datetime | None
    completed_at: datetime | None
    disclaimer: str
    scorecard: ScorecardOut | None
    transcript: list[TranscriptLine]


class AIUsageOut(BaseModel):
    interviews_started_today: int
    max_interviews_per_day: int
    spend_today_inr: str
    daily_spend_cap_inr: float
    calls_today: dict[str, int]
    tokens_today: dict[str, int]
    interviews_completed_30d: int
    avg_cost_per_interview_inr_30d: str
