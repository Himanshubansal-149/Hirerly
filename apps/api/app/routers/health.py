from fastapi import APIRouter, Response, status

from app.db.session import check_database

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(response: Response) -> dict[str, str]:
    """Liveness plus database reachability. Returns 503 when the database is down."""
    db_ok = await check_database()
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if db_ok else "degraded", "database": "ok" if db_ok else "unreachable"}
