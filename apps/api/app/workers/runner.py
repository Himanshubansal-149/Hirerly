"""Background worker: a Postgres-backed queue (no Redis) plus periodic maintenance.

- Claims one due job at a time with SELECT ... FOR UPDATE SKIP LOCKED, so several workers
  can run safely.
- Failures retry with exponential backoff; rate limits retry after the provider's delay.
- Every few minutes it expires stale invitations and finishes interviews past their time limit.

Runs inside the API process by default (RUN_WORKER_IN_API=true) because free hosting tiers have
no separate worker service. Standalone:  cd apps/api && uv run python -m app.workers.runner
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select, update

from app.core.config import get_settings
from app.db.models import BackgroundJob
from app.db.session import get_sessionmaker
from app.providers.llm import LLMRateLimited
from app.services import queue

logger = logging.getLogger(__name__)

POLL_SECONDS = 2.0
SWEEP_EVERY_SECONDS = 300
STALE_LOCK = timedelta(minutes=10)
MAX_BACKOFF_SECONDS = 1800

Handler = Callable[[dict[str, Any]], Awaitable[None]]


def _handlers() -> dict[str, Handler]:
    # Imported here to avoid import cycles at module load.
    from app.services import interviews, students

    return {
        queue.JOB_PARSE_RESUME: students.parse_resume_job,
        queue.JOB_SCORE_INTERVIEW: interviews.score_interview_job,
    }


async def run_once(handlers: dict[str, Handler] | None = None) -> bool:
    """Run at most one due job. Returns True if a job was processed."""
    handlers = handlers or _handlers()
    now = datetime.now(UTC)
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        job = await session.scalar(
            select(BackgroundJob)
            .where(
                or_(
                    (BackgroundJob.status == "queued") & (BackgroundJob.run_at <= now),
                    # Recover jobs whose worker died mid-run.
                    (BackgroundJob.status == "running")
                    & (BackgroundJob.locked_at < now - STALE_LOCK),
                )
            )
            .order_by(BackgroundJob.run_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job is None:
            return False
        job.status = "running"
        job.locked_at = now
        job.attempts += 1
        job_id, job_type, payload, attempts, max_attempts = (
            job.id,
            job.type,
            dict(job.payload),
            job.attempts,
            job.max_attempts,
        )
        await session.commit()

    handler = handlers.get(job_type)
    values: dict[str, Any]
    try:
        if handler is None:
            raise RuntimeError(f"no handler for job type {job_type!r}")
        await handler(payload)
        values = {"status": "done", "last_error": None, "locked_at": None}
    except Exception as exc:
        if isinstance(exc, LLMRateLimited):
            delay = exc.retry_after + 1
        else:
            delay = min(MAX_BACKOFF_SECONDS, 30 * 2 ** (attempts - 1))
        final = attempts >= max_attempts
        logger.warning(
            "background job failed",
            extra={
                "job_type": job_type,
                "attempt": attempts,
                "final": final,
                "error": f"{type(exc).__name__}: {str(exc)[:200]}",
            },
        )
        values = {
            "status": "failed" if final else "queued",
            "last_error": f"{type(exc).__name__}: {str(exc)[:500]}",
            "locked_at": None,
            "run_at": datetime.now(UTC) + timedelta(seconds=delay),
        }
    async with sessionmaker() as session:
        await session.execute(
            update(BackgroundJob).where(BackgroundJob.id == job_id).values(**values)
        )
        await session.commit()
    return True


async def sweep() -> None:
    from app.services import interviews

    async with get_sessionmaker()() as session:
        await interviews.sweep(session, get_settings())


async def worker_loop(stop: asyncio.Event) -> None:
    logger.info("background worker started")
    last_sweep = 0.0
    loop = asyncio.get_running_loop()
    while not stop.is_set():
        try:
            if loop.time() - last_sweep >= SWEEP_EVERY_SECONDS:
                last_sweep = loop.time()
                await sweep()
            worked = await run_once()
        except Exception:
            logger.exception("worker loop error")
            worked = False
        if not worked:
            try:
                await asyncio.wait_for(stop.wait(), timeout=POLL_SECONDS)
            except TimeoutError:
                pass
    logger.info("background worker stopped")


def main() -> None:
    from app.core.logging import configure_logging
    from app.core.loop import selector_event_loop

    configure_logging(get_settings().log_level)
    stop = asyncio.Event()
    with asyncio.Runner(loop_factory=selector_event_loop) as runner:
        try:
            runner.run(worker_loop(stop))
        except KeyboardInterrupt:
            stop.set()


if __name__ == "__main__":
    main()
