"""Dépendances, sérialiseurs et helpers partagés entre les routers."""

import re
from datetime import datetime, timezone
from typing import Any

from fastapi import Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ApplicationRecord, CandidateProfile, JobOfferRecord, User
from app.security import (
    AUTH_COOKIE_NAME,
    create_access_token,
    decode_access_token,
    effective_plan,
    extension_key_hint,
    get_usage_summary,
)
from app.services import totp_service
from app.settings import get_settings


def client_ip(request: Request) -> str:
    settings = get_settings()
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded.strip():
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def set_auth_cookie(response: Response, user: User, token: str | None = None) -> None:
    """Pose le cookie httpOnly du frontend web (le Bearer reste accepté pour API/extension)."""
    settings = get_settings()
    samesite = settings.cookie_samesite.lower() if settings.cookie_samesite else "lax"
    if samesite not in ("lax", "strict", "none"):
        samesite = "lax"
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token or create_access_token(user),
        max_age=settings.jwt_expire_hours * 3600,
        path="/",
        httponly=True,
        secure=settings.environment == "production" or samesite == "none",
        samesite=samesite,
    )


def get_or_create_profile(db: Session, user: User) -> CandidateProfile:
    profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
    if not profile:
        profile = CandidateProfile(
            user_id=user.id,
            target_roles=["Assistant Chef de Projet IT", "Business Analyst Junior"],
            contract_types=["Alternance"],
            positive_keywords=["Python", "SQL", "Agile", "Scrum", "Jira", "ERP", "CRM"],
            negative_keywords=["CDI uniquement", "Stage uniquement", "10 ans d'expérience minimum"],
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


def serialize_user(db: Session, user: User, raw_extension_key: str | None = None) -> dict[str, Any]:
    key_hash = getattr(user, "extension_api_key_hash", None)
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "is_owner": user.is_owner,
        "plan": effective_plan(user),
        "subscription_status": "owner_free" if user.is_owner else user.subscription_status,
        "extension_api_key": raw_extension_key or "",
        "extension_api_key_hint": extension_key_hint(key_hash, user.extension_api_key or ""),
        "email_verified": bool(getattr(user, "email_verified", False)),
        "mfa_enabled": bool(getattr(user, "mfa_enabled", False)),
        "preferred_lang": user.preferred_lang,
        "created_at": user.created_at.isoformat(),
        "usage": get_usage_summary(db, user),
    }


def serialize_profile(user: User, profile: CandidateProfile) -> dict[str, Any]:
    return {
        "full_name": user.full_name,
        "email": user.email,
        "preferred_lang": user.preferred_lang,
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
        "cv_stack": profile.cv_stack or [],
        "has_cv": bool(profile.cv_text),
        "target_roles": profile.target_roles or [],
        "level": profile.level,
        "contract_types": profile.contract_types or [],
        "positive_keywords": profile.positive_keywords or [],
        "negative_keywords": profile.negative_keywords or [],
        "target_companies": profile.target_companies or [],
        "secondary_companies": profile.secondary_companies or [],
        "excluded_companies": profile.excluded_companies or [],
        "min_score": profile.min_score,
        "salary_min": profile.salary_min,
        "ignore_non_alternance": profile.ignore_non_alternance,
        "daily_digest_enabled": bool(getattr(profile, "daily_digest_enabled", True)),
        "instant_alerts_enabled": bool(getattr(profile, "instant_alerts_enabled", True)),
        "alert_min_score": int(getattr(profile, "alert_min_score", 80) or 80),
        "alert_webhook_url": getattr(profile, "alert_webhook_url", "") or "",
        "telegram_chat_id": getattr(profile, "telegram_chat_id", "") or "",
        "custom_qa": profile.custom_qa or {},
    }


def _parse_job_age_days(job: JobOfferRecord) -> int | None:
    """Estime l'âge d'une offre en jours depuis date_publication ou created_at."""
    now = datetime.now(timezone.utc)
    raw = (job.date_publication or "").strip()
    if raw:
        iso_match = re.match(r"^(\d{4})-(\d{2})-(\d{2})", raw)
        if iso_match:
            try:
                dt = datetime(
                    int(iso_match.group(1)),
                    int(iso_match.group(2)),
                    int(iso_match.group(3)),
                    tzinfo=timezone.utc,
                )
                return max(0, (now - dt).days)
            except ValueError:
                pass
        low = raw.lower()
        if any(tok in low for tok in ("aujourd", "today", "just now", "à l'instant", "heure", "hour")):
            return 0
        if any(tok in low for tok in ("hier", "yesterday")):
            return 1
        days_match = re.search(r"(\d+)\s*(?:j|jour|jours|d|day|days)\b", low)
        if days_match:
            return int(days_match.group(1))
        weeks_match = re.search(r"(\d+)\s*(?:sem|semaine|semaines|w|week|weeks)\b", low)
        if weeks_match:
            return int(weeks_match.group(1)) * 7
        months_match = re.search(r"(\d+)\s*(?:mois|mo|month|months)\b", low)
        if months_match:
            return int(months_match.group(1)) * 30

    if job.created_at is not None:
        created = job.created_at if job.created_at.tzinfo else job.created_at.replace(tzinfo=timezone.utc)
        return max(0, (now - created).days)
    return None


def compute_ghost_risk(job: JobOfferRecord) -> dict[str, Any]:
    """Calcule un indicateur de fraîcheur / risque d'offre fantôme."""
    if bool(getattr(job, "is_closed", False)):
        return {"level": "closed", "age_days": _parse_job_age_days(job)}
    age_days = _parse_job_age_days(job)
    if age_days is not None and age_days >= 35:
        return {"level": "ghost", "age_days": age_days}
    if age_days is not None and age_days >= 14:
        return {"level": "aging", "age_days": age_days}
    return {"level": "fresh", "age_days": age_days}


def serialize_job(job: JobOfferRecord) -> dict[str, Any]:
    return {
        "id": job.id,
        "offer_hash": job.offer_hash,
        "titre": job.titre,
        "entreprise": job.entreprise,
        "localisation": job.localisation,
        "salaire": job.salaire,
        "date_publication": job.date_publication,
        "url": job.url,
        "apply_url": job.apply_url,
        "recruiter_email": job.recruiter_email,
        "description": job.description,
        "type_contrat": job.type_contrat,
        "source": job.source,
        "stack_detectee": job.stack_detectee or [],
        "score": job.score,
        "score_breakdown": job.score_breakdown or {},
        "is_new": job.is_new,
        "is_closed": bool(getattr(job, "is_closed", False)),
        "ghost_risk": compute_ghost_risk(job),
        "created_at": job.created_at.isoformat(),
    }


def serialize_application(app_rec: ApplicationRecord) -> dict[str, Any]:
    return {
        "id": app_rec.id,
        "job_id": app_rec.job_id,
        "offer_hash": app_rec.offer_hash,
        "titre": app_rec.titre,
        "entreprise": app_rec.entreprise,
        "url": app_rec.url,
        "channel": app_rec.channel,
        "status": app_rec.status,
        "cover_letter": app_rec.cover_letter,
        "answers": app_rec.answers or {},
        "notes": app_rec.notes,
        "applied_at": app_rec.applied_at.isoformat() if app_rec.applied_at else None,
        "created_at": app_rec.created_at.isoformat(),
        "updated_at": app_rec.updated_at.isoformat(),
    }


def request_jti(request: Request) -> str:
    auth_header = request.headers.get("authorization", "")
    raw_token = auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else ""
    if not raw_token:
        raw_token = request.cookies.get(AUTH_COOKIE_NAME, "")
    if not raw_token:
        return ""
    try:
        return str(decode_access_token(raw_token).get("jti") or "")
    except Exception:
        return ""


def verify_mfa_code(user: User, code: str) -> bool:
    """Vérifie un code TOTP (anti-rejeu via compteur) ou un code de secours (usage unique)."""
    counter = totp_service.verify_code(user.mfa_secret or "", code, int(getattr(user, "mfa_last_counter", 0) or 0))
    if counter is not None:
        user.mfa_last_counter = counter
        return True
    remaining = totp_service.consume_backup_code(code, getattr(user, "mfa_backup_code_hashes", []) or [])
    if remaining is not None:
        user.mfa_backup_code_hashes = remaining
        return True
    return False
