"""Routes de suivi des candidatures (Applications Tracker)."""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApplicationRecord, JobOfferRecord, User
from app.routers.deps import client_ip, serialize_application
from app.schemas import ApplicationCreateRequest, ApplicationUpdateRequest
from app.security import get_current_user, record_audit
from app.services.scraper_service import canonicalize_url

router = APIRouter(prefix="/api/applications", tags=["applications"])


@router.get("")
def list_applications(
    limit: int = Query(default=500, ge=1, le=2000),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    base = select(ApplicationRecord).where(ApplicationRecord.user_id == user.id)
    total = int(db.scalar(select(func.count()).select_from(base.subquery())) or 0)
    rows = db.scalars(
        base.order_by(ApplicationRecord.updated_at.desc()).limit(limit).offset(offset)
    ).all()
    return {"applications": [serialize_application(r) for r in rows], "total": total, "limit": limit, "offset": offset}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    clean_url = canonicalize_url(payload.url) or payload.url
    now = datetime.now(timezone.utc)
    offer_hash = ""
    if payload.job_id:
        job = db.scalar(
            select(JobOfferRecord).where(
                JobOfferRecord.id == payload.job_id,
                JobOfferRecord.user_id == user.id,
            )
        )
        if job:
            offer_hash = job.offer_hash

    rec = ApplicationRecord(
        user_id=user.id,
        job_id=payload.job_id,
        offer_hash=offer_hash,
        titre=payload.titre,
        entreprise=payload.entreprise,
        url=clean_url,
        channel=payload.channel,
        status=payload.status,
        cover_letter=payload.cover_letter,
        answers=payload.answers,
        notes=payload.notes,
        applied_at=now if payload.status == "applied" else None,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    record_audit(db, user.id, "application_created", client_ip(request))
    return serialize_application(rec)


@router.patch("/{app_id}")
def update_application(
    app_id: int,
    payload: ApplicationUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rec = db.scalar(
        select(ApplicationRecord).where(
            ApplicationRecord.id == app_id,
            ApplicationRecord.user_id == user.id,
        )
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Application not found")

    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(rec, k, v)
    if data.get("status") == "applied" and not rec.applied_at:
        rec.applied_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(rec)
    return serialize_application(rec)


@router.delete("/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    app_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    rec = db.scalar(
        select(ApplicationRecord).where(
            ApplicationRecord.id == app_id,
            ApplicationRecord.user_id == user.id,
        )
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Application not found")
    db.delete(rec)
    db.commit()
