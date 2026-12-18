import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimiter
from app.routers import (
    admin,
    applications,
    companies,
    health,
    interviews,
    jobs,
    me,
    students,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    stop = asyncio.Event()
    tasks: list[asyncio.Task] = []
    if settings.app_env != "test":
        if settings.embeddings_provider == "local":
            # Load (and on first run download) the embedding model in the background.
            from app.providers.embeddings import get_embedder

            tasks.append(asyncio.create_task(asyncio.to_thread(get_embedder().embed, ["warm up"])))
        if settings.run_worker_in_api and settings.database_url:
            from app.workers.runner import worker_loop

            tasks.append(asyncio.create_task(worker_loop(stop)))
    yield
    stop.set()
    for task in tasks:
        try:
            await asyncio.wait_for(task, timeout=10)
        except Exception:
            logger.warning("background task did not stop cleanly")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="Hirerly API", version="0.1.0", lifespan=lifespan)
    app.state.rate_limiter = RateLimiter()
    install_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    app.include_router(health.router)

    api_v1 = APIRouter(prefix="/api/v1")
    for module in (me, students, companies, jobs, applications, interviews, admin):
        api_v1.include_router(module.router)
    app.include_router(api_v1)

    return app


app = create_app()
