"""AI screening interviews: invite -> start -> answers -> finish -> background scoring.

State machine: invited -> in_progress -> completed | flagged;  invited -> expired.
One attempt per application. Every answer is committed before any LLM call that depends on it.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.models import (
    Application,
    Company,
    Consent,
    Interview,
    InterviewMessage,
    Job,
    Scorecard,
    StudentProfile,
)
from app.db.session import get_sessionmaker
from app.providers.llm import (
    LLMClient,
    LLMError,
    LLMInvalidOutput,
    LLMRateLimited,
    LLMResult,
    get_llm,
)
from app.services import ai_budget, queue
from app.services import interview_engine as engine
from app.services.users import CURRENT_CONSENT_VERSIONS

logger = logging.getLogger(__name__)

START_FAILED = "The interview could not start. Please try again shortly."
ANSWER_GRACE = timedelta(seconds=30)  # network slack after the time limit
DISCLAIMER = (
    "This AI assessment is a recommendation to help you review applicants. It can be wrong. "
    "The hiring decision is yours."
)


def _now() -> datetime:
    return datetime.now(UTC)


def create_invite(
    session: AsyncSession, application_id: uuid.UUID, settings: Settings
) -> Interview:
    interview = Interview(
        application_id=application_id,
        status="invited",
        invite_expires_at=_now() + timedelta(days=settings.interview_invite_days),
    )
    session.add(interview)
    return interview


def _add_usage(interview: Interview, result: LLMResult, cost: Decimal) -> None:
    interview.total_input_tokens += result.input_tokens
    interview.total_output_tokens += result.output_tokens
    interview.cost_estimate_inr = (interview.cost_estimate_inr or Decimal(0)) + cost


def _job_dict(job: Job) -> dict[str, Any]:
    return {
        "title": job.title,
        "required_skills": job.required_skills,
        "description": job.description,
        "interview_focus": job.interview_focus,
    }


def candidate_summary(profile: StudentProfile) -> dict[str, Any]:
    """What the question planner may know. No name, college, phone, email or location."""
    parsed = profile.resume_parsed or {}
    skills = list(dict.fromkeys([*profile.skills, *(parsed.get("skills") or [])]))
    projects = [
        f"{p.get('title')}: {(p.get('description') or '')[:200]}"
        for p in (profile.projects or parsed.get("projects") or [])[:4]
    ]
    experience = [
        f"{e.get('role')} ({(e.get('summary') or '')[:150]})"
        for e in (parsed.get("experience") or [])[:3]
    ]
    education = " ".join(filter(None, [profile.degree, profile.branch]))
    if profile.graduation_year:
        education += f", graduating {profile.graduation_year}"
    return {
        "skills": skills,
        "projects": "; ".join(projects),
        "experience": "; ".join(experience),
        "education": education.strip(),
    }


# ---- Loading and state ----------------------------------------------------------------------


async def _load_for_student(
    session: AsyncSession, student_id: uuid.UUID, interview_id: uuid.UUID, *, lock: bool = False
) -> tuple[Interview, Application, Job]:
    stmt = (
        select(Interview, Application, Job)
        .join(Application, Application.id == Interview.application_id)
        .join(Job, Job.id == Application.job_id)
        .where(Interview.id == interview_id, Application.student_id == student_id)
        .execution_options(populate_existing=True)
    )
    if lock:
        stmt = stmt.with_for_update(of=Interview)
    row = (await session.execute(stmt)).first()
    if row is None:
        raise AppError(404, "interview_not_found", "Interview not found.")
    return row[0], row[1], row[2]


async def _messages(session: AsyncSession, interview_id: uuid.UUID) -> list[InterviewMessage]:
    rows = await session.scalars(
        select(InterviewMessage)
        .where(InterviewMessage.interview_id == interview_id)
        .order_by(InterviewMessage.sequence)
        .execution_options(populate_existing=True)
    )
    return list(rows)


def _state(
    interview: Interview,
    job: Job,
    company_name: str,
    messages: list[InterviewMessage],
    settings: Settings,
) -> dict[str, Any]:
    questions = (interview.question_plan or {}).get("questions", [])
    current = None
    if interview.status == "in_progress" and messages and messages[-1].role == "interviewer":
        last = messages[-1]
        current = {
            "sequence": last.sequence,
            "text": last.content,
            "number": int(last.meta.get("question_index", 0)) + 1,
            "is_followup": bool(last.meta.get("is_followup")),
        }
    return {
        "id": interview.id,
        "status": interview.status,
        "job_title": job.title,
        "company_name": company_name,
        "question_count": len(questions) or job.interview_question_count,
        "current_question": current,
        "invite_expires_at": interview.invite_expires_at,
        "started_at": interview.started_at,
        "deadline": interview.expires_at,
        "completed_at": interview.completed_at,
        "time_limit_minutes": settings.interview_time_limit_minutes,
        "max_answer_chars": engine.MAX_ANSWER_CHARS,
        "consent_version": CURRENT_CONSENT_VERSIONS["ai_interview"],
    }


async def _company_name(session: AsyncSession, job: Job) -> str:
    return await session.scalar(select(Company.name).where(Company.id == job.company_id)) or ""


async def get_state(
    session: AsyncSession, student_id: uuid.UUID, interview_id: uuid.UUID, settings: Settings
) -> dict[str, Any]:
    interview, application, job = await _load_for_student(
        session, student_id, interview_id, lock=True
    )
    await _apply_time_rules(session, interview, application, settings)
    return _state(
        interview,
        job,
        await _company_name(session, job),
        await _messages(session, interview.id),
        settings,
    )


async def _apply_time_rules(
    session: AsyncSession, interview: Interview, application: Application, settings: Settings
) -> None:
    """Lazily expire invitations and close interviews past their time limit."""
    now = _now()
    if interview.status == "invited" and interview.invite_expires_at <= now:
        _expire(interview, application)
        await session.commit()
    elif (
        interview.status == "in_progress"
        and interview.expires_at is not None
        and now > interview.expires_at + ANSWER_GRACE
    ):
        _finish(session, interview, application, "time_limit")
        await session.commit()


def _expire(interview: Interview, application: Application) -> None:
    interview.status = "expired"
    if application.status == "interview_pending":
        # Not charged. The application stays with the company as a normal one.
        application.status = "applied"
        application.status_changed_at = _now()


def _finish(
    session: AsyncSession, interview: Interview, application: Application, reason: str
) -> None:
    interview.status = "completed"
    interview.completed_at = _now()
    interview.end_reason = reason
    interview.scoring_status = "pending"
    if application.status == "interview_pending":
        application.status = "interview_completed"
        application.status_changed_at = _now()
    # Phase 5: deduct one screening credit from the company here (same transaction).
    queue.enqueue(session, queue.JOB_SCORE_INTERVIEW, {"interview_id": str(interview.id)})


# ---- Start ----------------------------------------------------------------------------------


async def start(
    session: AsyncSession,
    llm: LLMClient,
    settings: Settings,
    student_id: uuid.UUID,
    interview_id: uuid.UUID,
    consent_version: str,
    ip: str | None,
) -> dict[str, Any]:
    interview, application, job = await _load_for_student(
        session, student_id, interview_id, lock=True
    )
    company_name = await _company_name(session, job)
    if interview.status == "in_progress":  # refresh / double click: just return the state
        return _state(
            interview, job, company_name, await _messages(session, interview.id), settings
        )
    if interview.status != "invited":
        raise AppError(409, "interview_not_startable", f"This interview is {interview.status}.")
    if interview.invite_expires_at <= _now():
        _expire(interview, application)
        await session.commit()
        raise AppError(409, "invite_expired", "This interview invitation has expired.")
    current = CURRENT_CONSENT_VERSIONS["ai_interview"]
    if consent_version != current:
        raise AppError(
            409,
            "consent_version_mismatch",
            "Please read the latest AI Interview Notice.",
            {"current_version": current},
        )
    if application.status != "interview_pending":
        raise AppError(409, "interview_not_startable", "This application is no longer open.")

    await ai_budget.check_interview_capacity(session, settings)

    profile = await session.scalar(
        select(StudentProfile).where(StudentProfile.user_id == student_id)
    )
    n = job.interview_question_count
    system, user = engine.build_plan_prompt(_job_dict(job), candidate_summary(profile), n)
    plan = None
    for _attempt in range(2):
        try:
            result, cost = await ai_budget.call_llm(
                session,
                llm,
                settings,
                purpose="interview_plan",
                model=settings.llm_interview_model,
                system=system,
                user=user,
                max_tokens=4000,
                entity_type="interview",
                entity_id=interview.id,
            )
            _add_usage(interview, result, cost)
            plan = engine.parse_plan(result.data, n)
            interview.model_used = result.model
            break
        except (LLMInvalidOutput, ValueError) as exc:
            logger.warning("invalid interview plan", extra={"error": str(exc)[:200]})
        except LLMRateLimited:
            await session.commit()  # keep the usage log
            raise AppError(
                503, "ai_busy", "The interviewer is busy right now. Please try again in a minute."
            ) from None
        except LLMError as exc:
            await session.commit()
            raise AppError(503, "ai_unavailable", START_FAILED) from exc
    if plan is None:
        await session.commit()
        raise AppError(
            503, "ai_unavailable", "The interview could not start. Please try again shortly."
        )

    now = _now()
    interview.status = "in_progress"
    interview.started_at = now
    interview.expires_at = now + timedelta(minutes=settings.interview_time_limit_minutes)
    interview.question_plan = {
        "questions": [q.model_dump() for q in plan.questions],
        "rubric_version": engine.RUBRIC_VERSION,
    }
    interview.current_index = 0
    interview.consent_version = consent_version
    interview.consented_at = now
    await session.execute(
        insert(Consent)
        .values(user_id=student_id, type="ai_interview", version=consent_version, ip_address=ip)
        .on_conflict_do_nothing(constraint="consents_user_type_version_key")
    )
    session.add(
        InterviewMessage(
            interview_id=interview.id,
            sequence=1,
            role="interviewer",
            content=plan.questions[0].text,
            meta={"question_index": 0, "is_followup": False},
        )
    )
    await session.commit()
    return _state(interview, job, company_name, await _messages(session, interview.id), settings)


# ---- Answers --------------------------------------------------------------------------------


async def answer(
    session: AsyncSession,
    llm: LLMClient,
    settings: Settings,
    student_id: uuid.UUID,
    interview_id: uuid.UUID,
    *,
    question_sequence: int,
    text: str,
    meta: dict[str, Any],
) -> dict[str, Any]:
    interview, application, job = await _load_for_student(
        session, student_id, interview_id, lock=True
    )
    company_name = await _company_name(session, job)
    if interview.status != "in_progress":
        raise AppError(409, "interview_not_in_progress", f"This interview is {interview.status}.")
    messages = await _messages(session, interview.id)
    last = messages[-1]
    if last.role != "interviewer" or last.sequence != question_sequence:
        # Double submit or a stale tab: the client should reload the current state.
        raise AppError(409, "stale_question", "This question was already answered. Reloading.")

    late = _now() > (interview.expires_at or _now()) + ANSWER_GRACE
    answer_msg = InterviewMessage(
        interview_id=interview.id,
        sequence=last.sequence + 1,
        role="candidate",
        content=text,
        meta={**meta, "question_index": last.meta.get("question_index", 0), "late": late},
    )
    session.add(answer_msg)
    if late:
        _finish(session, interview, application, "time_limit")
        await session.commit()
        return _state(
            interview, job, company_name, await _messages(session, interview.id), settings
        )

    questions = interview.question_plan["questions"]
    index = interview.current_index
    question = questions[index]
    followup_text = question["followup"]
    if settings.followup_mode == "llm":
        # Save the answer before calling the model, then re-lock and re-check.
        await session.commit()
        vague, followup_text = await _llm_vague(session, llm, settings, interview, question, text)
        interview, application, job = await _load_for_student(
            session, student_id, interview_id, lock=True
        )
        messages = await _messages(session, interview.id)
        if messages[-1].id != answer_msg.id or interview.status != "in_progress":
            return _state(interview, job, company_name, messages, settings)
    else:
        vague = engine.is_vague(text)

    turns = [m for m in messages if m.role == "interviewer"]
    followup_done = any(
        m.meta.get("question_index") == index and m.meta.get("is_followup") for m in turns
    )
    step = engine.next_step(
        n_questions=len(questions),
        current_index=index,
        followup_done=followup_done,
        interviewer_turns=len(turns),
        vague=vague,
    )
    next_seq = answer_msg.sequence + 1
    if step.action == "followup":
        session.add(
            InterviewMessage(
                interview_id=interview.id,
                sequence=next_seq,
                role="interviewer",
                content=followup_text,
                meta={"question_index": index, "is_followup": True},
            )
        )
    elif step.action == "next":
        interview.current_index = step.index
        session.add(
            InterviewMessage(
                interview_id=interview.id,
                sequence=next_seq,
                role="interviewer",
                content=questions[step.index]["text"],
                meta={"question_index": step.index, "is_followup": False},
            )
        )
    else:
        _finish(session, interview, application, "finished")
    await session.commit()
    return _state(interview, job, company_name, await _messages(session, interview.id), settings)


async def _llm_vague(session, llm, settings, interview, question, text) -> tuple[bool, str]:
    system, user = engine.build_followup_prompt(question["text"], text, question["followup"])
    try:
        result, cost = await ai_budget.call_llm(
            session,
            llm,
            settings,
            purpose="followup",
            model=settings.llm_interview_model,
            system=system,
            user=user,
            max_tokens=300,
            entity_type="interview",
            entity_id=interview.id,
        )
        _add_usage(interview, result, cost)
        await session.commit()
        vague = bool(result.data.get("vague"))
        followup = str(result.data.get("followup") or question["followup"])[:400]
        return vague, followup
    except LLMError:
        await session.commit()
        return engine.is_vague(text), question["followup"]


ALLOWED_EVENTS = {"tab_hidden", "focus_lost", "paste", "copy"}


async def record_event(
    session: AsyncSession, student_id: uuid.UUID, interview_id: uuid.UUID, event_type: str
) -> None:
    interview, _application, _job = await _load_for_student(
        session, student_id, interview_id, lock=True
    )
    if interview.status != "in_progress":
        return
    events = dict(interview.integrity_events or {})
    events[event_type] = min(10_000, int(events.get(event_type, 0)) + 1)
    interview.integrity_events = events
    await session.commit()


# ---- Scoring (background job) ---------------------------------------------------------------


async def score_interview_job(payload: dict[str, Any]) -> None:
    async with get_sessionmaker()() as session:
        await score_interview(
            session, get_llm(), get_settings(), uuid.UUID(payload["interview_id"])
        )


async def score_interview(
    session: AsyncSession, llm: LLMClient, settings: Settings, interview_id: uuid.UUID
) -> None:
    row = (
        await session.execute(
            select(Interview, Application, Job)
            .join(Application, Application.id == Interview.application_id)
            .join(Job, Job.id == Application.job_id)
            .where(Interview.id == interview_id)
            .with_for_update(of=Interview)
        )
    ).first()
    if row is None:
        return
    interview, application, job = row
    if interview.scoring_status != "pending":
        return  # already scored, or handed to a human

    profile = await session.scalar(
        select(StudentProfile).where(StudentProfile.user_id == application.student_id)
    )
    messages = await _messages(session, interview.id)
    sensitive = [profile.full_name, profile.college_name or ""] if profile else []
    transcript = engine.format_transcript(
        [
            (m.role, engine.redact(m.content, sensitive) if m.role == "candidate" else m.content)
            for m in messages
        ]
    )
    system, user = engine.build_scoring_prompt(
        _job_dict(job), interview.question_plan or {}, transcript
    )

    output = None
    for _attempt in range(2):  # spec: retry once, then manual review
        try:
            result, cost = await ai_budget.call_llm(
                session,
                llm,
                settings,
                purpose="scoring",
                model=settings.llm_scoring_model,
                system=system,
                user=user,
                max_tokens=3000,
                entity_type="interview",
                entity_id=interview.id,
            )
            _add_usage(interview, result, cost)
            output = engine.parse_scorecard(result.data, transcript)
            model_used = result.model
            break
        except (LLMInvalidOutput, ValueError) as exc:
            logger.warning(
                "invalid scorecard",
                extra={"interview_id": str(interview.id), "error": str(exc)[:200]},
            )
    if output is None:
        interview.scoring_status = "needs_review"
        await session.commit()
        return

    answers = [(m.content, m.meta) for m in messages if m.role == "candidate"]
    others = await _other_answers(session, job.id, interview.id)
    flags = engine.integrity_flags(answers, interview.integrity_events or {}, others)
    overall = engine.overall_score(output)
    session.add(
        Scorecard(
            interview_id=interview.id,
            overall_score=overall,
            dimension_scores=output.dimension_scores.model_dump(),
            strengths=output.strengths,
            concerns=output.concerns,
            summary=output.summary,
            recommendation=engine.recommendation_for(overall),
            integrity_flags=flags,
            rubric_version=engine.RUBRIC_VERSION,
            model_used=model_used,
        )
    )
    interview.scoring_status = "done"
    if engine.should_flag(flags):
        interview.status = "flagged"
    await session.commit()


async def _other_answers(
    session: AsyncSession, job_id: uuid.UUID, interview_id: uuid.UUID
) -> list[str]:
    rows = await session.scalars(
        select(InterviewMessage.content)
        .join(Interview, Interview.id == InterviewMessage.interview_id)
        .join(Application, Application.id == Interview.application_id)
        .where(
            Application.job_id == job_id,
            Interview.id != interview_id,
            InterviewMessage.role == "candidate",
            func.length(InterviewMessage.content) >= 150,
        )
        .order_by(InterviewMessage.created_at.desc())
        .limit(300)
    )
    return list(rows)


# ---- Company view ---------------------------------------------------------------------------


async def company_scorecard(
    session: AsyncSession, company_id: uuid.UUID, interview_id: uuid.UUID
) -> dict[str, Any]:
    row = (
        await session.execute(
            select(Interview, Application)
            .join(Application, Application.id == Interview.application_id)
            .join(Job, Job.id == Application.job_id)
            .where(Interview.id == interview_id, Job.company_id == company_id)
        )
    ).first()
    if row is None:
        raise AppError(404, "interview_not_found", "Interview not found.")
    interview, application = row
    scorecard = await session.scalar(
        select(Scorecard).where(Scorecard.interview_id == interview.id)
    )
    messages = await _messages(session, interview.id)
    return {
        "interview_id": interview.id,
        "application_id": application.id,
        "status": interview.status,
        "scoring_status": interview.scoring_status,
        "end_reason": interview.end_reason,
        "started_at": interview.started_at,
        "completed_at": interview.completed_at,
        "disclaimer": DISCLAIMER,
        "scorecard": None
        if scorecard is None
        else {
            "overall_score": scorecard.overall_score,
            "recommendation": scorecard.recommendation,
            "dimension_scores": scorecard.dimension_scores,
            "strengths": scorecard.strengths,
            "concerns": scorecard.concerns,
            "summary": scorecard.summary,
            "integrity_flags": scorecard.integrity_flags,
            "rubric_version": scorecard.rubric_version,
        },
        "transcript": [
            {"role": m.role, "content": m.content, "is_followup": bool(m.meta.get("is_followup"))}
            for m in messages
        ],
    }


# ---- Periodic maintenance -------------------------------------------------------------------


async def sweep(session: AsyncSession, settings: Settings) -> dict[str, int]:
    """Expire stale invitations and finish interviews past their time limit."""
    now = _now()
    expired_rows = (
        await session.execute(
            select(Interview, Application)
            .join(Application, Application.id == Interview.application_id)
            .where(Interview.status == "invited", Interview.invite_expires_at <= now)
            .with_for_update(of=Interview, skip_locked=True)
            .limit(500)
        )
    ).all()
    for interview, application in expired_rows:
        _expire(interview, application)

    timed_out = (
        await session.execute(
            select(Interview, Application)
            .join(Application, Application.id == Interview.application_id)
            .where(Interview.status == "in_progress", Interview.expires_at < now - ANSWER_GRACE)
            .with_for_update(of=Interview, skip_locked=True)
            .limit(500)
        )
    ).all()
    for interview, application in timed_out:
        _finish(session, interview, application, "time_limit")
    await session.commit()
    return {"expired": len(expired_rows), "timed_out": len(timed_out)}


async def interview_for_application(
    session: AsyncSession, application_id: uuid.UUID
) -> Interview | None:
    return await session.scalar(select(Interview).where(Interview.application_id == application_id))
