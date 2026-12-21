from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.guards import public
from app.core.config import settings
from app.db.session import get_db
from app.services.rate_limit import ping_redis

router = APIRouter(tags=["health"])


@router.get("/health", dependencies=[Depends(public("liveness probe"))])
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", dependencies=[Depends(public("readiness probe"))])
def readiness(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    checks = {"database": "ok", "redis": "not_required", "timezone": settings.default_timezone}
    try:
        # A new, unmigrated database accepts SELECT 1 but cannot serve application requests.
        db.execute(text("SELECT users.id, pois.id, bookings.id FROM users, pois, bookings WHERE 1=0"))
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "DATABASE_UNAVAILABLE", "message": "Database readiness check failed."},
        ) from exc
    if settings.rate_limit_enabled:
        if not ping_redis():
            raise HTTPException(
                status_code=503,
                detail={"code": "REDIS_UNAVAILABLE", "message": "Rate limiting dependency is unavailable."},
            )
        checks["redis"] = "ok"
    return {"status": "ready", **checks}
