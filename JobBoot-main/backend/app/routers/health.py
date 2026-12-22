"""Endpoints de santé, readiness et outil public de match-check."""

from typing import Any

from fastapi import APIRouter, Depends, Response
from sqlalchemy import text as sa_text
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import PublicMatchCheckRequest
from app.services.ai_service import quick_match_check
from app.settings import get_settings

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health() -> dict[str, str]:
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment,
    }


@router.get("/api/health/ready")
def health_ready(response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Readiness probe : DB répond-elle ? (Redis optionnel)."""
    db_ok = True
    try:
        db.execute(sa_text("SELECT 1"))
    except Exception:
        db_ok = False
    redis_ok: bool | None = None
    redis_url = getattr(get_settings(), "redis_url", "")
    if redis_url:
        try:
            import redis as redis_lib

            redis_ok = bool(redis_lib.from_url(redis_url, socket_connect_timeout=2).ping())
        except Exception:
            redis_ok = False
    ready = db_ok
    if not ready:
        response.status_code = 503
    return {"status": "ready" if ready else "degraded", "db": db_ok, "redis": redis_ok}


@router.post("/api/public/match-check")
def public_match_check(payload: PublicMatchCheckRequest) -> dict[str, Any]:
    return quick_match_check(
        cv_text=payload.cv_text,
        job_description=payload.job_description,
        lang=payload.lang,
    )
