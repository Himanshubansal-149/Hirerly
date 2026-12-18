"""Keep job and student embeddings up to date (local model, run in a thread pool).

Failures never block the user action: the embedding stays NULL and matching treats the
semantic component as neutral.
"""

import logging

from fastapi.concurrency import run_in_threadpool

from app.db.models import Job, StudentProfile
from app.providers.embeddings import get_embedder
from app.services.resume_parser import embedding_text

logger = logging.getLogger(__name__)


async def embed(text: str) -> list[float] | None:
    try:
        vectors = await run_in_threadpool(get_embedder().embed, [text])
        return vectors[0]
    except Exception:
        logger.exception("embedding failed")
        return None


def job_text(job: Job) -> str:
    return f"{job.title}. Skills: {', '.join(job.required_skills)}.\n{job.description}"


def profile_text(profile: StudentProfile) -> str:
    parsed = profile.resume_parsed or {}
    skills = list(dict.fromkeys([*profile.skills, *(parsed.get("skills") or [])]))
    return embedding_text(skills, profile.projects or [], profile.resume_text)


async def refresh_job_embedding(job: Job) -> None:
    job.job_embedding = await embed(job_text(job))


async def refresh_profile_embedding(profile: StudentProfile) -> None:
    profile.resume_embedding = await embed(profile_text(profile))
