"""Point d'entrée FastAPI du SaaS commercial JobBoot."""

import hashlib
import json
import os
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session
from starlette.datastructures import MutableHeaders

from app.database import get_db, init_db
from app.models import ApplicationRecord, AuditEvent, CandidateProfile, JobOfferRecord, ScrapeRun, TailorCache, User, UserSession
from app.schemas import (
    AdminPlanUpdateRequest,
    ApplicationCreateRequest,
    ApplicationUpdateRequest,
    ChangeEmailRequest,
    ChangePasswordRequest,
    CheckoutRequest,
    ClaimOwnerRequest,
    DeleteAccountRequest,
    DiscoverRequest,
    EmailApplyRequest,
    ExtensionAutofillRequest,
    ExtensionLogRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MfaCodeRequest,
    MfaDisableRequest,
    MfaVerifyRequest,
    ProfileUpdateRequest,
    PublicMatchCheckRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TailorRequest,
    VerifyEmailRequest,
)
from app.security import (
    AUTH_COOKIE_NAME,
    check_and_consume_quota,
    check_login_throttle,
    consume_email_verification_token,
    consume_password_reset_token,
    create_access_token,
    create_email_verification_token,
    create_mfa_challenge_token,
    create_password_reset_token,
    decode_access_token,
    effective_plan,
    extension_key_hint,
    extension_key_sentinel,
    generate_extension_api_key,
    get_current_user,
    get_usage_summary,
    hash_extension_api_key,
    hash_password,
    record_audit,
    record_login_attempt,
    require_owner,
    revoke_all_sessions,
    revoke_session_by_jti,
    verify_password,
    verify_password_dummy,
)
from app.services.ai_service import generate_tailored_application, quick_match_check
from app.services.cv_pdf_service import build_tailored_cv_pdf
from app.services.billing_service import (
    create_checkout_session,
    create_portal_session,
    process_stripe_webhook,
)
from app.services.email_apply import send_application_email, send_password_reset_email, send_verification_email
from app.services import totp_service
from app.services.freshness_service import check_jobs_freshness
from app.services.storage_service import delete_cv, save_cv
from app.services.scraper_service import (
    apply_context_dict_to_profile,
    canonicalize_url,
    parse_uploaded_cv,
    run_discovery_for_user,
)
from app.rate_limit import RateLimitMiddleware
from app.settings import PLAN_CONFIGS, get_settings


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    # Fail-fast : refuse de démarrer en production sans JWT_SECRET fort/non-placeholder
    settings.resolved_jwt_secret()
    os.makedirs(settings.upload_dir, exist_ok=True)
    init_db()
    yield


import logging

_settings = get_settings()
logging.basicConfig(
    level=getattr(logging, _settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("jobboot")

# Optional Sentry integration
if getattr(_settings, "sentry_dsn", ""):
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration

        sentry_sdk.init(dsn=_settings.sentry_dsn, integrations=[FastApiIntegration()])
        logger.info("Sentry initialized")
    except Exception as exc:  # pragma: no cover
        logger.warning("Sentry init failed: %s", exc)

app = FastAPI(title="JobBoot SaaS API", version="2.0.0", lifespan=lifespan)

try:
    from prometheus_fastapi_instrumentator import Instrumentator

    Instrumentator().instrument(app).expose(app)
except Exception as exc:  # pragma: no cover
    logger.warning("Prometheus instrumentation disabled: %s", exc)

_settings = get_settings()
_origins = [o.strip() for o in _settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_origin_regex=r"^chrome-extension://.*$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware, requests_per_minute=max(1, int(getattr(_settings, "rate_limit_requests_per_minute", 120) or 120)), redis_url=getattr(_settings, "redis_url", ""), trust_proxy_headers=bool(getattr(_settings, "trust_proxy_headers", False)))
app.add_middleware(GZipMiddleware, minimum_size=1024)


class SecurityHeadersMiddleware:
    """Headers de securite sur toutes les reponses (ASGI pur, n'interfere pas avec le streaming PDF)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        settings = get_settings()
        forwarded_proto = ""
        for key, val in scope.get("headers", []):
            if key == b"x-forwarded-proto":
                forwarded_proto = val.decode("latin-1")
                break
        use_hsts = settings.environment == "production" or scope.get("scheme") == "https" or forwarded_proto == "https"

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if "x-request-id" not in headers:
                    headers["X-Request-ID"] = uuid.uuid4().hex
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                headers.setdefault(
                    "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"
                )
                headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
                if path not in ("/docs", "/redoc", "/openapi.json"):
                    headers.setdefault(
                        "Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
                    )
                if use_hsts:
                    headers.setdefault(
                        "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
                    )
                if path.startswith("/api/auth/") and "cache-control" not in headers:
                    headers["Cache-Control"] = "private, no-store"
            await send(message)

        await self.app(scope, receive, send_wrapper)


app.add_middleware(SecurityHeadersMiddleware)


def _client_ip(request: Request) -> str:
    settings = get_settings()
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded.strip():
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def _set_auth_cookie(response: Response, user: User, token: str | None = None) -> None:
    """Pose le cookie httpOnly du frontend web (le Bearer reste accepté pour API/extension)."""
    settings = get_settings()
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token or create_access_token(user),
        max_age=settings.jwt_expire_hours * 3600,
        path="/",
        httponly=True,
        secure=settings.environment == "production",
        samesite="lax",
    )


def _get_or_create_profile(db: Session, user: User) -> CandidateProfile:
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


def _serialize_user(db: Session, user: User, raw_extension_key: str | None = None) -> dict[str, Any]:
    # La cle d'extension n'est retournee en clair qu'a la creation/rotation
    # (raw_extension_key) ; sinon seul un indice (suffixe du hash) est expose.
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


def _serialize_profile(user: User, profile: CandidateProfile) -> dict[str, Any]:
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
        "custom_qa": profile.custom_qa or {},
    }


def _serialize_job(job: JobOfferRecord) -> dict[str, Any]:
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
        "created_at": job.created_at.isoformat(),
    }


def _serialize_application(app_rec: ApplicationRecord) -> dict[str, Any]:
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


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict[str, str]:
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment,
    }


@app.get("/api/health/ready")
def health_ready(response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Readiness probe : DB repond-elle ? (Redis optionnel)."""
    from sqlalchemy import text as sa_text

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
    ready = db_ok and redis_ok is not False
    if not ready:
        response.status_code = 503
    return {"status": "ready" if ready else "degraded", "db": db_ok, "redis": redis_ok}


@app.post("/api/public/match-check")
def public_match_check(payload: PublicMatchCheckRequest) -> dict[str, Any]:
    return quick_match_check(
        cv_text=payload.cv_text,
        job_description=payload.job_description,
        lang=payload.lang,
    )


# ---------------------------------------------------------------------------
# Auth & Owner Free-Bypass
# ---------------------------------------------------------------------------

@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    email_norm = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == email_norm)):
        # Message generique (ne confirme pas quel champ est refuse).
        raise HTTPException(status_code=400, detail="Unable to create an account with these details.")

    settings = get_settings()
    is_owner = bool(settings.owner_email and email_norm == settings.owner_email.strip().lower())
    raw_ext_key = generate_extension_api_key()
    ext_key_hash = hash_extension_api_key(raw_ext_key)
    user = User(
        email=email_norm,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        is_owner=is_owner,
        plan="owner" if is_owner else "free",
        subscription_status="owner_free" if is_owner else "active",
        extension_api_key=extension_key_sentinel(ext_key_hash),
        extension_api_key_hash=ext_key_hash,
        email_verified=is_owner,
        preferred_lang=payload.preferred_lang,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    _get_or_create_profile(db, user)
    token = create_access_token(user, db, _client_ip(request), request.headers.get("user-agent", ""))
    _set_auth_cookie(response, user, token)
    record_audit(db, user.id, "register", _client_ip(request))
    if not is_owner:
        try:
            raw_verify = create_email_verification_token(db, user)
            send_verification_email(user, raw_verify)
        except Exception as exc:
            logger.warning("Verification email failed for user %s: %s", user.id, exc)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(db, user, raw_extension_key=raw_ext_key),
    }


@app.post("/api/auth/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    email_norm = payload.email.strip().lower()
    client_ip = _client_ip(request)
    check_login_throttle(db, email_norm, client_ip)
    user = db.scalar(select(User).where(User.email == email_norm))
    if not user:
        verify_password_dummy(payload.password)  # timing uniforme anti-enumeration
        record_login_attempt(db, email_norm, client_ip, success=False)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not verify_password(payload.password, user.password_hash):
        record_login_attempt(db, email_norm, client_ip, success=False)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    record_login_attempt(db, email_norm, client_ip, success=True)

    settings = get_settings()
    if settings.owner_email and email_norm == settings.owner_email.strip().lower() and not user.is_owner:
        user.is_owner = True
        user.plan = "owner"
        user.subscription_status = "owner_free"
        db.commit()
        db.refresh(user)

    _get_or_create_profile(db, user)
    # Etape 2FA : mot de passe OK mais MFA active -> jeton court, pas de session.
    if getattr(user, "mfa_enabled", False):
        record_audit(db, user.id, "login_mfa_required", client_ip)
        return {
            "mfa_required": True,
            "mfa_token": create_mfa_challenge_token(user),
            "token_type": "mfa",
            "user": _serialize_user(db, user),
        }
    token = create_access_token(user, db, client_ip, request.headers.get("user-agent", ""))
    _set_auth_cookie(response, user, token)
    record_audit(db, user.id, "login_success", client_ip)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _serialize_user(db, user),
    }


@app.get("/api/auth/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    _get_or_create_profile(db, user)
    return _serialize_user(db, user)


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    # Revocation reelle de la session courante (le meme JWT ne marchera plus ensuite).
    raw_token = ""
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        raw_token = auth_header[7:].strip()
    if not raw_token:
        raw_token = request.cookies.get(AUTH_COOKIE_NAME, "")
    if raw_token:
        try:
            payload = decode_access_token(raw_token)
            if payload.get("jti"):
                revoke_session_by_jti(db, str(payload["jti"]))
        except Exception:
            pass
    record_audit(db, user.id, "logout", _client_ip(request))
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@app.post("/api/auth/rotate-extension-key")
def rotate_extension_key(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    raw_ext_key = generate_extension_api_key()
    ext_key_hash = hash_extension_api_key(raw_ext_key)
    user.extension_api_key_hash = ext_key_hash
    user.extension_api_key = extension_key_sentinel(ext_key_hash)
    db.commit()
    record_audit(db, user.id, "extension_key_rotated", _client_ip(request))
    return {"extension_api_key": raw_ext_key}


@app.post("/api/auth/claim-owner")
def claim_owner(
    payload: ClaimOwnerRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    settings = get_settings()
    if not settings.owner_bootstrap_secret or not secrets.compare_digest(
        payload.bootstrap_secret, settings.owner_bootstrap_secret
    ):
        raise HTTPException(status_code=403, detail="Invalid owner bootstrap secret")
    user.is_owner = True
    user.plan = "owner"
    user.subscription_status = "owner_free"
    db.commit()
    db.refresh(user)
    record_audit(db, user.id, "owner_claimed", _client_ip(request))
    return _serialize_user(db, user)


@app.post("/api/auth/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    """Demande de reset : réponse générique toujours 200 (anti-énumération d'emails)."""
    email_norm = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email_norm))
    if user:
        raw_token = create_password_reset_token(db, user)
        record_audit(db, user.id, "password_reset_requested", _client_ip(request))
        try:
            send_password_reset_email(user, raw_token)
        except Exception as exc:
            logger.warning("Password reset email failed for user %s: %s", user.id, exc)
    return {"status": "ok", "message": "If this email exists, a reset link has been sent."}


@app.post("/api/auth/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    user = consume_password_reset_token(db, payload.token)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")
    user.password_hash = hash_password(payload.new_password)
    user.password_version = (getattr(user, "password_version", 0) or 0) + 1
    db.commit()
    record_audit(db, user.id, "password_changed", _client_ip(request))
    return {"status": "ok", "message": "Password updated. Please log in again."}


@app.delete("/api/auth/me")
def delete_account(
    payload: DeleteAccountRequest,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Suppression de compte (RGPD) : mot de passe requis, cascade DB + CV supprime."""
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid password")
    profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
    cv_path = profile.cv_path if profile else ""
    record_audit(db, user.id, "account_deleted", _client_ip(request))
    db.delete(user)
    db.commit()
    if cv_path:
        try:
            delete_cv(cv_path)
        except Exception:
            pass
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return {"status": "deleted"}


# ---------------------------------------------------------------------------
# Verification d'email, changement d'identifiants, MFA, sessions
# ---------------------------------------------------------------------------


@app.post("/api/auth/verify-email")
def verify_email(payload: VerifyEmailRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    user = consume_email_verification_token(db, payload.token)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")
    user.email_verified = True
    db.commit()
    record_audit(db, user.id, "email_verified", _client_ip(request))
    return {"status": "ok", "message": "Email verified."}


@app.post("/api/auth/resend-verification")
def resend_verification(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    if not getattr(user, "email_verified", False):
        try:
            raw_token = create_email_verification_token(db, user)
            send_verification_email(user, raw_token)
        except Exception as exc:
            logger.warning("Verification resend failed for user %s: %s", user.id, exc)
    return {"status": "ok", "message": "If your email still needs verification, a new link has been sent."}


@app.post("/api/auth/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=401, detail="Current password is incorrect")
    user.password_hash = hash_password(payload.new_password)
    user.password_version = (getattr(user, "password_version", 0) or 0) + 1
    db.commit()
    db.refresh(user)
    # Autres appareils deconnectes (pv), celui-ci recoit un nouveau token valide.
    token = create_access_token(user, db, _client_ip(request), request.headers.get("user-agent", ""))
    _set_auth_cookie(response, user, token)
    record_audit(db, user.id, "password_changed", _client_ip(request))
    return {"access_token": token, "token_type": "bearer", "status": "ok"}


@app.post("/api/auth/change-email")
def change_email(
    payload: ChangeEmailRequest,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid password")
    new_email = payload.new_email.strip().lower()
    existing = db.scalar(select(User).where(User.email == new_email))
    if existing and existing.id != user.id:
        raise HTTPException(status_code=400, detail="Unable to use this email address.")
    user.email = new_email
    user.email_verified = False
    user.password_version = (getattr(user, "password_version", 0) or 0) + 1
    db.commit()
    db.refresh(user)
    token = create_access_token(user, db, _client_ip(request), request.headers.get("user-agent", ""))
    _set_auth_cookie(response, user, token)
    record_audit(db, user.id, "email_changed", _client_ip(request))
    try:
        raw_token = create_email_verification_token(db, user)
        send_verification_email(user, raw_token)
    except Exception as exc:
        logger.warning("Verification email after change failed for user %s: %s", user.id, exc)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(db, user)}


def _verify_mfa_code(user: User, code: str) -> bool:
    """Verifie un code TOTP (anti-rejeu via compteur) ou un code de secours (usage unique)."""
    counter = totp_service.verify_code(user.mfa_secret or "", code, int(getattr(user, "mfa_last_counter", 0) or 0))
    if counter is not None:
        user.mfa_last_counter = counter
        return True
    remaining = totp_service.consume_backup_code(code, getattr(user, "mfa_backup_code_hashes", []) or [])
    if remaining is not None:
        user.mfa_backup_code_hashes = remaining
        return True
    return False


@app.post("/api/auth/mfa/setup")
def mfa_setup(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    if getattr(user, "mfa_enabled", False):
        raise HTTPException(status_code=400, detail="MFA is already enabled")
    secret = totp_service.generate_secret()
    backup_codes = totp_service.generate_backup_codes(8)
    user.mfa_secret = secret
    user.mfa_last_counter = 0
    user.mfa_backup_code_hashes = [totp_service.hash_backup_code(c) for c in backup_codes]
    db.commit()
    record_audit(db, user.id, "mfa_setup_started", _client_ip(request))
    return {
        "secret": secret,
        "otpauth_url": totp_service.otpauth_url(secret, user.email),
        "backup_codes": backup_codes,
    }


@app.post("/api/auth/mfa/confirm")
def mfa_confirm(payload: MfaCodeRequest, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    if not user.mfa_secret:
        raise HTTPException(status_code=400, detail="Run MFA setup first")
    if not _verify_mfa_code(user, payload.code):
        db.rollback()
        raise HTTPException(status_code=400, detail="Invalid authentication code")
    user.mfa_enabled = True
    db.commit()
    record_audit(db, user.id, "mfa_enabled", _client_ip(request))
    return {"status": "ok", "message": "MFA enabled."}


@app.post("/api/auth/mfa/disable")
def mfa_disable(payload: MfaDisableRequest, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid password")
    if not _verify_mfa_code(user, payload.code):
        db.rollback()
        raise HTTPException(status_code=400, detail="Invalid authentication code")
    user.mfa_enabled = False
    user.mfa_secret = ""
    user.mfa_last_counter = 0
    user.mfa_backup_code_hashes = []
    db.commit()
    record_audit(db, user.id, "mfa_disabled", _client_ip(request))
    return {"status": "ok", "message": "MFA disabled."}


@app.post("/api/auth/mfa/verify")
def mfa_verify(payload: MfaVerifyRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    decoded = decode_access_token(payload.mfa_token)
    if decoded.get("typ") != "mfa":
        raise HTTPException(status_code=401, detail="Invalid MFA challenge token")
    try:
        user_id = int(decoded.get("sub"))
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid MFA challenge token") from None
    user = db.get(User, user_id)
    if not user or not getattr(user, "mfa_enabled", False):
        raise HTTPException(status_code=401, detail="MFA is not enabled for this account")
    client_ip = _client_ip(request)
    if not _verify_mfa_code(user, payload.code):
        db.rollback()
        record_login_attempt(db, user.email, client_ip, success=False)
        raise HTTPException(status_code=401, detail="Invalid authentication code")
    db.commit()
    record_login_attempt(db, user.email, client_ip, success=True)
    token = create_access_token(user, db, client_ip, request.headers.get("user-agent", ""))
    _set_auth_cookie(response, user, token)
    record_audit(db, user.id, "login_success", client_ip)
    return {"access_token": token, "token_type": "bearer", "user": _serialize_user(db, user)}


def _request_jti(request: Request) -> str:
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


@app.get("/api/auth/sessions")
def list_sessions(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    current_jti = _request_jti(request)
    rows = db.scalars(
        select(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .order_by(UserSession.created_at.desc())
        .limit(20)
    ).all()
    return {
        "sessions": [
            {
                "jti": row.jti,
                "ip": row.ip,
                "user_agent": row.user_agent,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "last_seen_at": row.last_seen_at.isoformat() if row.last_seen_at else None,
                "current": row.jti == current_jti,
            }
            for row in rows
        ]
    }


@app.delete("/api/auth/sessions/{jti}")
def revoke_session(jti: str, request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    row = db.scalar(select(UserSession).where(UserSession.jti == jti, UserSession.user_id == user.id))
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    was_current = jti == _request_jti(request)
    revoke_session_by_jti(db, jti)
    record_audit(db, user.id, "session_revoked", _client_ip(request))
    if was_current:
        response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return {"status": "revoked"}


# ---------------------------------------------------------------------------
# Profile & CV
# ---------------------------------------------------------------------------

@app.get("/api/profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    profile = _get_or_create_profile(db, user)
    return _serialize_profile(user, profile)


@app.put("/api/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = _get_or_create_profile(db, user)
    data = payload.model_dump(exclude_unset=True)

    if "full_name" in data and data["full_name"] is not None:
        user.full_name = data.pop("full_name").strip()
    if "preferred_lang" in data and data["preferred_lang"] is not None:
        user.preferred_lang = data.pop("preferred_lang")

    for field_name, val in data.items():
        if hasattr(profile, field_name):
            setattr(profile, field_name, val)

    db.commit()
    db.refresh(user)
    db.refresh(profile)
    return _serialize_profile(user, profile)


@app.post("/api/profile/cv")
async def upload_cv(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    content = await file.read(8 * 1024 * 1024 + 1)
    if len(content) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="CV PDF exceeds 8 MB limit")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF")

    try:
        cv_data = parse_uploaded_cv(content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Unable to parse PDF: {exc}") from exc

    profile = _get_or_create_profile(db, user)
    previous_cv_path = profile.cv_path
    stored_path = save_cv(user.id, file.filename or "cv.pdf", content)

    profile.cv_filename = os.path.basename(file.filename or "cv.pdf")
    profile.cv_path = stored_path
    profile.cv_text = cv_data.texte_brut
    profile.cv_stack = cv_data.stack_technique
    if not user.full_name and cv_data.nom:
        user.full_name = cv_data.nom

    db.commit()
    db.refresh(profile)
    if previous_cv_path and previous_cv_path != stored_path:
        delete_cv(previous_cv_path)
    return {
        "cv_filename": profile.cv_filename,
        "detected_name": cv_data.nom,
        "cv_stack": cv_data.stack_technique,
        "text_length": len(cv_data.texte_brut),
    }


@app.post("/api/profile/import-context")
async def import_context_json(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_bytes = await file.read(2 * 1024 * 1024 + 1)
    if len(raw_bytes) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="context.json exceeds 2 MB limit")
    try:
        raw = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON file: {exc}") from exc

    profile = _get_or_create_profile(db, user)
    apply_context_dict_to_profile(profile, raw)
    db.commit()
    db.refresh(profile)
    return _serialize_profile(user, profile)


# ---------------------------------------------------------------------------
# Jobs Discovery, Scoring, Tailoring & Email Apply
# ---------------------------------------------------------------------------

@app.get("/api/jobs")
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
        # Recherche en SQL (plus de filtrage Python sur toutes les lignes)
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
        "jobs": [_serialize_job(r) for r in rows],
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


def _enqueue_discovery(user_id: int, run_id: int, max_queries: int, sources: dict[str, bool] | None) -> None:
    """Enfile la veille sur Celery. Lève en cas de broker indisponible (fallback synchrone côté endpoint)."""
    from app.tasks import run_discovery_task

    run_discovery_task.apply_async(args=[user_id, run_id, max_queries, sources])


@app.post("/api/jobs/check-freshness")
def check_freshness(
    limit: int = Query(default=30, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Re-vérifie les URLs d'offres récentes et ferme celles qui ont expiré."""
    return check_jobs_freshness(db, user, limit=limit)


@app.post("/api/jobs/discover")
def discover_jobs(
    payload: DiscoverRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    check_and_consume_quota(db, user, "scrape")
    record_audit(db, user.id, "scrape_started", _client_ip(request))
    profile = _get_or_create_profile(db, user)
    settings = get_settings()

    queued_run: ScrapeRun | None = None
    if settings.redis_url:
        # Mode async (Redis disponible, ex. Docker) : run "queued" + tâche Celery.
        # Le frontend suit l'avancement via recent_runs de GET /api/jobs.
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
        except Exception as exc:  # broker down -> fallback synchrone ci-dessous
            logger.warning("Celery enqueue failed (%s), falling back to synchronous discovery", exc)

    # Mode synchrone (dev sans Redis, ou broker indisponible)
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


@app.patch("/api/jobs/{job_id}/seen")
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


@app.delete("/api/jobs/{job_id}")
def delete_job(
    job_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Suppression definitive d'une offre (les candidatures liees sont conservees, job_id -> NULL)."""
    job = db.scalar(
        select(JobOfferRecord).where(JobOfferRecord.id == job_id, JobOfferRecord.user_id == user.id)
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    db.delete(job)
    db.commit()
    record_audit(db, user.id, "job_deleted", _client_ip(request))
    return {"status": "deleted"}


_TAILOR_CACHE_TTL_DAYS = 7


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


@app.post("/api/jobs/{job_id}/tailor")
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

    profile = _get_or_create_profile(db, user)
    cache_key = _tailor_cache_key(user, profile, job, payload.questions, payload.lang)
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
        questions=payload.questions,
        lang=payload.lang,
        job_record=job,
    )
    _put_tailor_cache(db, user.id, job.id, cache_key, result)
    record_audit(db, user.id, "tailor_generated", _client_ip(request))
    return result


@app.post("/api/jobs/{job_id}/tailored-cv")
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

    profile = _get_or_create_profile(db, user)
    cache_key = _tailor_cache_key(user, profile, job, payload.questions, payload.lang)
    tailored = _get_tailor_cache(db, cache_key)
    if tailored is None:
        # Même quota IA que /tailor : la génération du PDF repose sur la même génération IA.
        # Un résultat déjà généré (cache) ne reconsomme pas de quota.
        check_and_consume_quota(db, user, "ai_tailor")
        tailored = generate_tailored_application(
            user=user,
            profile=profile,
            job_title=job.titre,
            company=job.entreprise,
            description=job.description,
            questions=payload.questions,
            lang=payload.lang,
            job_record=job,
        )
        _put_tailor_cache(db, user.id, job.id, cache_key, tailored)
        record_audit(db, user.id, "tailor_generated", _client_ip(request))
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


@app.post("/api/jobs/{job_id}/apply-email")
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
    profile = _get_or_create_profile(db, user)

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
        "application": _serialize_application(app_rec),
    }


# ---------------------------------------------------------------------------
# Applications Tracker
# ---------------------------------------------------------------------------

@app.get("/api/applications")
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
    return {"applications": [_serialize_application(r) for r in rows], "total": total, "limit": limit, "offset": offset}


@app.post("/api/applications", status_code=status.HTTP_201_CREATED)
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
    record_audit(db, user.id, "application_created", _client_ip(request))
    return _serialize_application(rec)


@app.patch("/api/applications/{app_id}")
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
    return _serialize_application(rec)


@app.delete("/api/applications/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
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


# ---------------------------------------------------------------------------
# Billing & Stripe
# ---------------------------------------------------------------------------

@app.get("/api/billing/plans")
def get_plans(response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "public, max-age=300"
    return {"plans": PLAN_CONFIGS}


@app.post("/api/billing/checkout")
def checkout(
    payload: CheckoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return create_checkout_session(db, user, payload.plan)


@app.post("/api/billing/portal")
def billing_portal(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return create_portal_session(user)


@app.post("/api/billing/dev-activate")
def dev_activate_plan(
    payload: CheckoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Simulation d'activation d'abonnement uniquement hors production et sans Stripe live."""
    settings = get_settings()
    if settings.environment == "production" or settings.stripe_secret_key:
        raise HTTPException(status_code=403, detail="Dev activation disabled when Stripe/production is active")
    if not user.is_owner:
        user.plan = payload.plan
        user.subscription_status = "active"
        db.commit()
        db.refresh(user)
    return _serialize_user(db, user)


@app.post("/api/billing/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    body = await request.body()
    return process_stripe_webhook(db, body, stripe_signature)


# ---------------------------------------------------------------------------
# Chrome Extension Auto-Apply Endpoints
# ---------------------------------------------------------------------------

@app.get("/api/extension/profile")
def extension_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    profile = _get_or_create_profile(db, user)
    name_parts = (user.full_name or "").strip().split(" ", 1)
    first_name = name_parts[0] if name_parts and name_parts[0] else ""
    last_name = name_parts[1] if len(name_parts) > 1 else ""

    return {
        "user": _serialize_user(db, user),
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


@app.get("/api/extension/check-applied")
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


@app.post("/api/extension/autofill-answers")
def extension_autofill_answers(
    payload: ExtensionAutofillRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    check_and_consume_quota(db, user, "extension_autofill")
    profile = _get_or_create_profile(db, user)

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


@app.post("/api/extension/log-application")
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
        return _serialize_application(existing)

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
    return _serialize_application(rec)


# ---------------------------------------------------------------------------
# Owner Admin Routes (Protected)
# ---------------------------------------------------------------------------

@app.get("/api/admin/overview")
def admin_overview(
    user_limit: int = Query(default=500, ge=1, le=5000),
    _owner: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    # Agregats SQL (GROUP BY) : pas de chargement de tous les utilisateurs pour compter.
    total_users = int(db.scalar(select(func.count(User.id))) or 0)
    total_jobs = int(db.scalar(select(func.count(JobOfferRecord.id))) or 0)
    total_apps = int(db.scalar(select(func.count(ApplicationRecord.id))) or 0)
    price_case = case(
        (User.plan == "pro", int(PLAN_CONFIGS["pro"]["price_eur"])),
        (User.plan == "turbo", int(PLAN_CONFIGS["turbo"]["price_eur"])),
        else_=0,
    )
    est_mrr = int(
        db.scalar(select(func.coalesce(func.sum(price_case), 0)).where(User.is_owner.is_(False))) or 0
    )
    plan_rows = db.execute(
        select(
            case(
                (User.is_owner.is_(True), "owner"),
                (User.plan.in_(["free", "pro", "turbo"]), User.plan),
                else_="free",
            ),
            func.count(User.id),
        ).group_by(
            case(
                (User.is_owner.is_(True), "owner"),
                (User.plan.in_(["free", "pro", "turbo"]), User.plan),
                else_="free",
            )
        )
    ).all()
    plan_counts = {str(plan): int(count) for plan, count in plan_rows}

    users = (
        db.scalars(select(User).order_by(User.created_at.desc()).limit(user_limit)).all()
    )

    return {
        "total_users": total_users,
        "total_jobs_tracked": total_jobs,
        "total_applications": total_apps,
        "estimated_mrr_eur": est_mrr,
        "plan_breakdown": plan_counts,
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "is_owner": u.is_owner,
                "plan": effective_plan(u),
                "subscription_status": u.subscription_status,
                "created_at": u.created_at.isoformat(),
            }
            for u in users
        ],
    }


@app.get("/api/admin/analytics")
def admin_analytics(_owner: User = Depends(require_owner), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Analytics first-party (aucun tracker tiers) : inscriptions + evenements produit 30 j."""
    now = datetime.now(timezone.utc)
    since_7d = now - timedelta(days=7)
    since_30d = now - timedelta(days=30)
    signups_total = int(db.scalar(select(func.count(User.id))) or 0)
    signups_7d = int(db.scalar(select(func.count(User.id)).where(User.created_at >= since_7d)) or 0)
    signups_30d = int(db.scalar(select(func.count(User.id)).where(User.created_at >= since_30d)) or 0)
    verified = int(db.scalar(select(func.count(User.id)).where(User.email_verified.is_(True))) or 0)
    mfa_users = int(db.scalar(select(func.count(User.id)).where(User.mfa_enabled.is_(True))) or 0)
    event_rows = db.execute(
        select(AuditEvent.event_type, func.count(AuditEvent.id))
        .where(AuditEvent.created_at >= since_30d)
        .group_by(AuditEvent.event_type)
    ).all()
    events_30d = {str(evt): int(count) for evt, count in event_rows}
    return {
        "signups": {"total": signups_total, "last_7d": signups_7d, "last_30d": signups_30d},
        "email_verified_users": verified,
        "mfa_users": mfa_users,
        "events_30d": events_30d,
        "activation_30d": {
            "scrape_started": events_30d.get("scrape_started", 0),
            "tailor_generated": events_30d.get("tailor_generated", 0),
            "application_created": events_30d.get("application_created", 0),
        },
    }


@app.patch("/api/admin/users/{target_user_id}/plan")
def admin_update_user_plan(
    target_user_id: int,
    payload: AdminPlanUpdateRequest,
    request: Request,
    _owner: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    target = db.get(User, target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target.plan = payload.plan
    if payload.is_owner is not None:
        target.is_owner = payload.is_owner
    if target.is_owner:
        target.plan = "owner"
        target.subscription_status = "owner_free"
    db.commit()
    db.refresh(target)
    record_audit(db, target.id, "admin_plan_changed", _client_ip(request), detail=f"plan={target.plan}")
    return _serialize_user(db, target)
