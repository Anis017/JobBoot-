"""Routes dédiées à l'extension Chrome Auto-Apply MV3."""

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApplicationRecord, User
from app.routers.deps import get_or_create_profile, serialize_application, serialize_user
from app.schemas import ExtensionAutofillRequest, ExtensionLogRequest
from app.security import check_and_consume_quota, get_current_user
from app.services.ai_service import generate_tailored_application
from app.services.scraper_service import canonicalize_url

router = APIRouter(prefix="/api/extension", tags=["extension"])


@router.get("/profile")
def extension_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    profile = get_or_create_profile(db, user)
    name_parts = (user.full_name or "").strip().split(" ", 1)
    first_name = name_parts[0] if name_parts and name_parts[0] else ""
    last_name = name_parts[1] if len(name_parts) > 1 else ""

    return {
        "user": serialize_user(db, user),
        "autofill": {
            "full_name": user.full_name,
            "first_name": first_name,
            "last_name": last_name,
            "email": user.email,
            "phone": profile.phone,
            "location": profile.location,
            "linkedin_url": profile.linkedin_url,
            "portfolio_url": profile.portfolio_url,
            "school": profile.school,
            "education_level": profile.education_level,
            "study_rhythm": profile.study_rhythm,
            "availability_date": profile.availability_date,
            "contract_duration": profile.contract_duration,
            "work_authorization": profile.work_authorization,
            "cv_filename": profile.cv_filename,
            "custom_qa": profile.custom_qa or {},
        },
    }


@router.get("/check-applied")
def extension_check_applied(
    url: str = Query(default=""),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    clean_url = canonicalize_url(url) or url
    existing = db.scalar(
        select(ApplicationRecord).where(
            ApplicationRecord.user_id == user.id,
            ApplicationRecord.url == clean_url,
        )
    )
    return {
        "already_applied": bool(existing),
        "status": existing.status if existing else None,
        "applied_at": existing.applied_at.isoformat() if existing and existing.applied_at else None,
    }


@router.post("/autofill-answers")
def extension_autofill_answers(
    payload: ExtensionAutofillRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    check_and_consume_quota(db, user, "extension_autofill")
    profile = get_or_create_profile(db, user)

    generated = generate_tailored_application(
        user=user,
        profile=profile,
        job_title=payload.job_title or "Poste ciblé",
        company=payload.company or "",
        description=payload.description or "",
        questions=payload.fields,
        lang=payload.lang,
    )
    return {
        "provider": generated.get("provider", "template"),
        "cover_letter": generated.get("cover_letter", ""),
        "answers": generated.get("screening_answers", {}),
    }


@router.post("/log-application")
def extension_log_application(
    payload: ExtensionLogRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    clean_url = canonicalize_url(payload.page_url) or payload.page_url
    existing = db.scalar(
        select(ApplicationRecord).where(
            ApplicationRecord.user_id == user.id,
            ApplicationRecord.url == clean_url,
        )
    )
    now = datetime.now(timezone.utc)
    if existing:
        existing.status = payload.status
        existing.answers = payload.answers or existing.answers
        existing.notes = payload.notes or existing.notes
        if payload.status == "applied" and not existing.applied_at:
            existing.applied_at = now
        db.commit()
        db.refresh(existing)
        return serialize_application(existing)

    rec = ApplicationRecord(
        user_id=user.id,
        titre=payload.job_title or "Offre externe",
        entreprise=payload.company,
        url=clean_url,
        channel=payload.channel,
        status=payload.status,
        answers=payload.answers,
        notes=payload.notes,
        applied_at=now if payload.status == "applied" else None,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return serialize_application(rec)
