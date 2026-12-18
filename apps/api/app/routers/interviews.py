import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.core.deps import CompanyContext, SessionDep, SettingsDep, require_approved_company
from app.core.deps import require_student as _require_student
from app.core.rate_limit import client_ip, enforce
from app.db.models import User
from app.providers.llm import LLMClient, get_llm
from app.schemas.interviews import (
    AnswerIn,
    CompanyInterviewOut,
    EventIn,
    InterviewStateOut,
    StartIn,
)
from app.services import interviews as svc

router = APIRouter(prefix="/interviews", tags=["interviews"])

StudentUser = Annotated[User, Depends(_require_student)]
ApprovedCompany = Annotated[CompanyContext, Depends(require_approved_company)]
LLMDep = Annotated[LLMClient, Depends(get_llm)]


@router.get("/{interview_id}", response_model=InterviewStateOut)
async def get_interview(
    interview_id: uuid.UUID, user: StudentUser, session: SessionDep, settings: SettingsDep
):
    """Student: current state, including the open question (used to resume after a refresh)."""
    return await svc.get_state(session, user.id, interview_id, settings)


@router.post("/{interview_id}/start", response_model=InterviewStateOut)
async def start_interview(
    interview_id: uuid.UUID,
    body: StartIn,
    request: Request,
    user: StudentUser,
    session: SessionDep,
    settings: SettingsDep,
    llm: LLMDep,
):
    """Student: accept the AI Interview Notice and begin. One attempt; idempotent once started."""
    enforce(request, "interview_start", str(user.id), limit=10, window_seconds=3600)
    return await svc.start(
        session, llm, settings, user.id, interview_id, body.consent_version, client_ip(request)
    )


@router.post("/{interview_id}/answer", response_model=InterviewStateOut)
async def answer_question(
    interview_id: uuid.UUID,
    body: AnswerIn,
    request: Request,
    user: StudentUser,
    session: SessionDep,
    settings: SettingsDep,
    llm: LLMDep,
):
    """Student: answer the open question; returns the next question or the completed state."""
    enforce(request, "interview_answer", str(user.id), limit=120, window_seconds=3600)
    meta = {
        "time_taken_ms": body.time_taken_ms,
        "paste_count": body.paste_count,
        "pasted_chars": body.pasted_chars,
    }
    return await svc.answer(
        session, llm, settings, user.id, interview_id,
        question_sequence=body.question_sequence, text=body.answer, meta=meta,
    )  # fmt: skip


@router.post("/{interview_id}/events", status_code=204)
async def interview_event(
    interview_id: uuid.UUID, body: EventIn, request: Request, user: StudentUser, session: SessionDep
) -> None:
    """Student browser telemetry: tab switches, focus loss, paste. Signals only."""
    enforce(request, "interview_events", str(user.id), limit=600, window_seconds=3600)
    await svc.record_event(session, user.id, interview_id, body.type)


@router.get("/{interview_id}/scorecard", response_model=CompanyInterviewOut)
async def scorecard(interview_id: uuid.UUID, ctx: ApprovedCompany, session: SessionDep):
    """Company: scorecard and transcript for an interview on one of its own jobs."""
    return await svc.company_scorecard(session, ctx.company.id, interview_id)
