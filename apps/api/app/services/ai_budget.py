"""AI usage logging and daily limits (spend cap and interviews per day).

Every LLM call goes through `call_llm`, which records tokens and estimated cost in `ai_usage`,
whether the call succeeded or not. Days are counted in India time (Asia/Kolkata).
"""

import logging
import uuid
from datetime import UTC, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import AIUsage, AuditLog, Interview
from app.providers.llm import LLMClient, LLMError, LLMResult
from app.services import audit

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")


def today_start_utc(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    local_midnight = datetime.combine(now.astimezone(IST).date(), time.min, tzinfo=IST)
    return local_midnight.astimezone(UTC)


def cost_inr(settings: Settings, input_tokens: int, output_tokens: int) -> Decimal:
    cost = (
        input_tokens * settings.llm_input_price_inr_per_mtok
        + output_tokens * settings.llm_output_price_inr_per_mtok
    ) / 1_000_000
    return Decimal(str(round(cost, 4)))


async def call_llm(
    session: AsyncSession,
    llm: LLMClient,
    settings: Settings,
    *,
    purpose: str,
    model: str,
    system: str,
    user: str,
    max_tokens: int,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
) -> tuple[LLMResult, Decimal]:
    """Call the LLM and log usage. The usage row is added to `session`; the caller commits."""
    try:
        result = await llm.complete_json(
            purpose=purpose, model=model, system=system, user=user, max_tokens=max_tokens
        )
    except LLMError as exc:
        if exc.input_tokens or exc.output_tokens:
            session.add(
                AIUsage(
                    purpose=purpose,
                    model=model,
                    input_tokens=exc.input_tokens,
                    output_tokens=exc.output_tokens,
                    cost_inr=cost_inr(settings, exc.input_tokens, exc.output_tokens),
                    ok=False,
                    entity_type=entity_type,
                    entity_id=entity_id,
                )
            )
        raise
    cost = cost_inr(settings, result.input_tokens, result.output_tokens)
    session.add(
        AIUsage(
            purpose=purpose,
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_inr=cost,
            ok=True,
            entity_type=entity_type,
            entity_id=entity_id,
        )
    )
    return result, cost


async def spend_today(session: AsyncSession) -> Decimal:
    total = await session.scalar(
        select(func.coalesce(func.sum(AIUsage.cost_inr), 0)).where(
            AIUsage.created_at >= today_start_utc()
        )
    )
    return Decimal(total or 0)


async def interviews_started_today(session: AsyncSession) -> int:
    n = await session.scalar(
        select(func.count()).select_from(Interview).where(Interview.started_at >= today_start_utc())
    )
    return int(n or 0)


async def check_interview_capacity(session: AsyncSession, settings: Settings) -> None:
    """Raise 503 if a new interview may not start today. Alerts the admin once per day."""
    started = await interviews_started_today(session)
    spent = await spend_today(session)
    over_count = started >= settings.max_interviews_per_day
    over_spend = settings.daily_ai_spend_cap_inr > 0 and spent >= Decimal(
        str(settings.daily_ai_spend_cap_inr)
    )
    if not (over_count or over_spend):
        return

    already_alerted = await session.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(
            AuditLog.action == "ai.daily_limit_reached",
            AuditLog.created_at >= today_start_utc(),
        )
    )
    if not already_alerted:
        meta = {"interviews_started": started, "spend_inr": str(spent)}
        # Phase 4 turns this into an email to ADMIN_EMAIL.
        logger.error("AI daily limit reached: new interviews paused", extra=meta)
        audit.record(
            session,
            actor_id=None,
            action="ai.daily_limit_reached",
            entity_type="system",
            entity_id=None,
            meta=meta,
        )
        await session.commit()
    raise AppError(
        503,
        "ai_capacity_reached",
        "AI interviews are paused for today because of high demand. Your invitation is still "
        "valid: please try again tomorrow.",
    )
