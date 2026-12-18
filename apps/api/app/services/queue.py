"""Enqueue background jobs (handled by app/workers/runner.py)."""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BackgroundJob

JOB_PARSE_RESUME = "parse_resume"
JOB_SCORE_INTERVIEW = "score_interview"


def enqueue(
    session: AsyncSession,
    job_type: str,
    payload: dict[str, Any],
    *,
    delay_seconds: float = 0,
    max_attempts: int = 8,
) -> BackgroundJob:
    """Adds the job to `session`; it becomes visible to the worker when the caller commits."""
    job = BackgroundJob(
        type=job_type,
        payload=payload,
        status="queued",
        max_attempts=max_attempts,
        run_at=datetime.now(UTC) + timedelta(seconds=delay_seconds),
    )
    session.add(job)
    return job
