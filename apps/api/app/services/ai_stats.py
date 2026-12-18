"""AI usage summary for the admin."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.models import AIUsage, Interview
from app.schemas.interviews import AIUsageOut
from app.services.ai_budget import interviews_started_today, spend_today, today_start_utc


async def summary(session: AsyncSession, settings: Settings) -> AIUsageOut:
    start = today_start_utc()
    rows = await session.execute(
        select(
            AIUsage.purpose,
            func.count(),
            func.coalesce(func.sum(AIUsage.input_tokens + AIUsage.output_tokens), 0),
        )
        .where(AIUsage.created_at >= start)
        .group_by(AIUsage.purpose)
    )
    calls, tokens = {}, {}
    for purpose, n, t in rows.all():
        calls[purpose] = int(n)
        tokens[purpose] = int(t)
    since = datetime.now(UTC) - timedelta(days=30)
    n_done, avg_cost = (
        await session.execute(
            select(func.count(), func.coalesce(func.avg(Interview.cost_estimate_inr), 0)).where(
                Interview.completed_at >= since
            )
        )
    ).one()
    return AIUsageOut(
        interviews_started_today=await interviews_started_today(session),
        max_interviews_per_day=settings.max_interviews_per_day,
        spend_today_inr=str(await spend_today(session)),
        daily_spend_cap_inr=settings.daily_ai_spend_cap_inr,
        calls_today=calls,
        tokens_today=tokens,
        interviews_completed_30d=int(n_done),
        avg_cost_per_interview_inr_30d=str(round(Decimal(avg_cost), 4)),
    )
