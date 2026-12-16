from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimiter
from app.routers import admin, applications, companies, health, jobs, me, students


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(title="Hirerly API", version="0.1.0")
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
    for module in (me, students, companies, jobs, applications, admin):
        api_v1.include_router(module.router)
    app.include_router(api_v1)

    return app


app = create_app()
