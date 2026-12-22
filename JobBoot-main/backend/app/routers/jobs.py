"""Routes de découverte d'offres, fraîcheur, génération IA (tailor / CV PDF) et candidature email."""

import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApplicationRecord, CandidateProfile, JobOfferRecord, ScrapeRun, TailorCache, User
from app.routers.deps import client_ip, get_or_create_profile, serialize_application, serialize_job
from app.schemas import DiscoverRequest, EmailApplyRequest, TailorRequest
from app.security import check_and_consume_quota, get_current_user, record_audit
from app.services.ai_service import generate_tailored_application
from app.services.cv_pdf_service import build_tailored_cv_pdf
from app.services.email_apply import send_application_email
from app.services.freshness_service import check_jobs_freshness
from app.services.scraper_service import run_discovery_for_user
from app.settings import get_settings

logger = logging.getLogger("jobboot")
router = APIRouter(prefix="/api/jobs", tags=["jobs"])

_TAILOR_CACHE_TTL_DAYS = 7


def _enqueue_discovery(user_id: int, run_id: int, max_queries: int, sources: dict[str, bool] | None) -> None:
    """Enfile la veille sur Celery. Lève en cas de broker indisponible (fallback synchrone côté endpoint)."""
    from app.tasks import run_discovery_task

    run_discovery_task.apply_async(args=[user_id, run_id, max_queries, sources])


def _tailor_cache_key(user: User, profile: CandidateProfile, job: JobOfferRecord, questions: list[str], lang: str) -> str:
    fingerprint = json.dumps(
        {
            "u": user.id,
            "j": job.id,
            "t": job.titre,
            "c": job.entreprise,
            "d": hashlib.sha256((job.description or "").encode("utf-8")).hexdigest()[:16],
            "q": sorted(questions or []),
            "l": lang,
            "p_stack": profile.cv_stack or [],
            "p_roles": profile.target_roles or [],
            "p_cv": hashlib.sha256((profile.cv_text or "").encode("utf-8")).hexdigest()[:16],
            "p_updated": profile.updated_at.isoformat() if profile.updated_at else "",
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()


def _get_tailor_cache(db: Session, cache_key: str) -> dict[str, Any] | None:
    row = db.scalar(select(TailorCache).where(TailorCache.cache_key == cache_key))
    if not row:
        return None
    created = row.created_at
    if created is not None:
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - created > timedelta(days=_TAILOR_CACHE_TTL_DAYS):
            return None
    return row.result


def _put_tailor_cache(db: Session, user_id: int, job_id: int, cache_key: str, result: dict[str, Any]) -> None:
    try:
        existing = db.scalar(select(TailorCache).where(TailorCache.cache_key == cache_key))
        if existing:
            existing.result = result
        else:
            db.add(TailorCache(user_id=user_id, job_id=job_id, cache_key=cache_key, result=result))
        db.commit()
    except Exception:
        db.rollback()


def _get_or_generate_tailor(
    db: Session,
    user: User,
    profile: CandidateProfile,
    job: JobOfferRecord,
    questions: list[str],
    lang: str,
    ip: str,
) -> dict[str, Any]:
    cache_key = _tailor_cache_key(user, profile, job, questions, lang)
    cached = _get_tailor_cache(db, cache_key)
    if cached is not None:
        return cached
    check_and_consume_quota(db, user, "ai_tailor")
    result = generate_tailored_application(
        user=user,
        profile=profile,
        job_title=job.titre,
        company=job.entreprise,
        description=job.description,
        questions=questions,
        lang=lang,
        job_record=job,
    )
    _put_tailor_cache(db, user.id, job.id, cache_key, result)
    record_audit(db, user.id, "tailor_generated", ip)
    return result


@router.get("")
def list_jobs(
    min_score: int = Query(default=0, ge=0, le=100),
    source: str = Query(default=""),
    search: str = Query(default=""),
    only_new: bool = Query(default=False),
    include_closed: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(JobOfferRecord).where(
        JobOfferRecord.user_id == user.id,
        JobOfferRecord.score >= min_score,
    )
    if source:
        stmt = stmt.where(JobOfferRecord.source == source)
    if only_new:
        stmt = stmt.where(JobOfferRecord.is_new.is_(True))
    if not include_closed:
        stmt = stmt.where(JobOfferRecord.is_closed.is_(False))
    if search.strip():
        term = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{term}%"
        stmt = stmt.where(
            JobOfferRecord.titre.ilike(pattern, escape="\\")
            | JobOfferRecord.entreprise.ilike(pattern, escape="\\")
            | JobOfferRecord.localisation.ilike(pattern, escape="\\")
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    stmt = stmt.order_by(JobOfferRecord.score.desc(), JobOfferRecord.created_at.desc())
    rows = db.scalars(stmt.limit(limit).offset(offset)).all()

    runs = db.scalars(
        select(ScrapeRun)
        .where(ScrapeRun.user_id == user.id)
        .order_by(ScrapeRun.created_at.desc())
        .limit(5)
    ).all()

    return {
        "jobs": [serialize_job(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "recent_runs": [
            {
                "id": run.id,
                "status": run.status,
                "total_raw": run.total_raw,
                "total_saved": run.total_saved,
                "stats": run.stats,
                "errors": run.errors,
                "created_at": run.created_at.isoformat(),
            }
            for run in runs
        ],
    }


@router.post("/check-freshness")
def check_freshness(
    limit: int = Query(default=30, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Re-vérifie les URLs d'offres récentes et ferme celles qui ont expiré."""
    return check_jobs_freshness(db, user, limit=limit)


@router.post("/discover")
def discover_jobs(
    payload: DiscoverRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    check_and_consume_quota(db, user, "scrape")
    record_audit(db, user.id, "scrape_started", client_ip(request))
    profile = get_or_create_profile(db, user)
    settings = get_settings()

    queued_run: ScrapeRun | None = None
    if settings.redis_url:
        queued_run = ScrapeRun(user_id=user.id, status="queued")
        db.add(queued_run)
        db.commit()
        db.refresh(queued_run)
        try:
            _enqueue_discovery(user.id, queued_run.id, payload.max_queries, payload.sources)
            return {
                "run_id": queued_run.id,
                "status": "queued",
                "queue_mode": "async",
                "total_raw": 0,
                "total_saved": 0,
                "stats": {},
                "errors": [],
            }
        except Exception as exc:
            logger.warning("Celery enqueue failed (%s), falling back to synchronous discovery", exc)

    run = run_discovery_for_user(
        db,
        user,
        profile,
        max_queries=payload.max_queries,
        sources_override=payload.sources,
        existing_run=queued_run,
    )
    return {
        "run_id": run.id,
        "status": run.status,
        "queue_mode": "sync",
        "total_raw": run.total_raw,
        "total_saved": run.total_saved,
        "stats": run.stats,
        "errors": run.errors,
    }


@router.patch("/{job_id}/seen")
def mark_job_seen(
    job_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.scalar(
        select(JobOfferRecord).where(JobOfferRecord.id == job_id, JobOfferRecord.user_id == user.id)
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.is_new = False
    db.commit()
    return {"id": job.id, "is_new": job.is_new}


@router.delete("/{job_id}")
def delete_job(
    job_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Suppression définitive d'une offre (les candidatures liées sont conservées, job_id -> NULL)."""
    job = db.scalar(
        select(JobOfferRecord).where(JobOfferRecord.id == job_id, JobOfferRecord.user_id == user.id)
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    db.delete(job)
    db.commit()
    record_audit(db, user.id, "job_deleted", client_ip(request))
    return {"status": "deleted"}


@router.post("/{job_id}/tailor")
def tailor_job(
    job_id: int,
    payload: TailorRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.scalar(
        select(JobOfferRecord).where(JobOfferRecord.id == job_id, JobOfferRecord.user_id == user.id)
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    profile = get_or_create_profile(db, user)
    return _get_or_generate_tailor(db, user, profile, job, payload.questions, payload.lang, client_ip(request))


@router.post("/{job_id}/tailored-cv")
def download_tailored_cv(
    job_id: int,
    payload: TailorRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    job = db.scalar(
        select(JobOfferRecord).where(JobOfferRecord.id == job_id, JobOfferRecord.user_id == user.id)
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    profile = get_or_create_profile(db, user)
    tailored = _get_or_generate_tailor(db, user, profile, job, payload.questions, payload.lang, client_ip(request))
    pdf_bytes = build_tailored_cv_pdf(
        user=user,
        profile=profile,
        job=job,
        tailored=tailored,
        lang=payload.lang,
    )
    safe_company = "".join(c if c.isalnum() or c in "-_" else "_" for c in (job.entreprise or "company"))[:40]
    filename = f"CV_JobBoot_{safe_company}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/{job_id}/apply-email")
def apply_via_email(
    job_id: int,
    payload: EmailApplyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    job = db.scalar(
        select(JobOfferRecord).where(JobOfferRecord.id == job_id, JobOfferRecord.user_id == user.id)
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    existing_app = db.scalar(
        select(ApplicationRecord).where(
            ApplicationRecord.user_id == user.id,
            ApplicationRecord.offer_hash == job.offer_hash,
            ApplicationRecord.status == "applied",
        )
    )
    if existing_app:
        raise HTTPException(status_code=409, detail="Already applied to this offer")

    check_and_consume_quota(db, user, "email_apply")
    profile = get_or_create_profile(db, user)

    subject = payload.subject
    body = payload.body
    if not subject or not body:
        generated = generate_tailored_application(
            user=user,
            profile=profile,
            job_title=job.titre,
            company=job.entreprise,
            description=job.description,
            lang=payload.lang,
            job_record=job,
        )
        subject = subject or generated["email_subject"]
        body = body or generated["cover_letter"]

    delivery = send_application_email(
        user=user,
        profile=profile,
        to_email=payload.to_email,
        subject=subject,
        body=body,
        dry_run_override=payload.dry_run,
    )

    now = datetime.now(timezone.utc)
    app_rec = ApplicationRecord(
        user_id=user.id,
        job_id=job.id,
        offer_hash=job.offer_hash,
        titre=job.titre,
        entreprise=job.entreprise,
        url=job.url,
        channel="email",
        status="applied" if delivery["status"] == "sent" else "queued",
        cover_letter=body,
        notes=f"Email ({delivery['status']}) -> {payload.to_email}",
        applied_at=now if delivery["status"] == "sent" else None,
    )
    db.add(app_rec)
    job.is_new = False
    db.commit()
    db.refresh(app_rec)

    return {
        "delivery": delivery,
        "application": serialize_application(app_rec),
    }
