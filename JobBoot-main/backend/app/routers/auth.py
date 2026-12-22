"""Routes d'authentification, MFA, sessions et gestion de compte."""

import logging
import secrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import CandidateProfile, User, UserSession
from app.routers.deps import (
    client_ip,
    get_or_create_profile,
    request_jti,
    serialize_user,
    set_auth_cookie,
    verify_mfa_code,
)
from app.schemas import (
    ChangeEmailRequest,
    ChangePasswordRequest,
    ClaimOwnerRequest,
    DeleteAccountRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MfaCodeRequest,
    MfaDisableRequest,
    MfaVerifyRequest,
    RegisterRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)
from app.security import (
    AUTH_COOKIE_NAME,
    check_login_throttle,
    consume_email_verification_token,
    consume_password_reset_token,
    create_access_token,
    create_email_verification_token,
    create_mfa_challenge_token,
    create_password_reset_token,
    decode_access_token,
    extension_key_sentinel,
    generate_extension_api_key,
    get_current_user,
    hash_extension_api_key,
    hash_password,
    record_audit,
    record_login_attempt,
    revoke_session_by_jti,
    verify_password,
    verify_password_dummy,
)
from app.services import totp_service
from app.services.email_apply import send_password_reset_email, send_verification_email
from app.services.storage_service import delete_cv
from app.settings import get_settings

logger = logging.getLogger("jobboot")
router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    email_norm = payload.email.strip().lower()
    if db.scalar(select(User).where(User.email == email_norm)):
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
    get_or_create_profile(db, user)
    token = create_access_token(user, db, client_ip(request), request.headers.get("user-agent", ""))
    set_auth_cookie(response, user, token)
    record_audit(db, user.id, "register", client_ip(request))
    if not is_owner:
        try:
            raw_verify = create_email_verification_token(db, user)
            send_verification_email(user, raw_verify)
        except Exception as exc:
            logger.warning("Verification email failed for user %s: %s", user.id, exc)

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": serialize_user(db, user, raw_extension_key=raw_ext_key),
    }


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, Any]:
    email_norm = payload.email.strip().lower()
    ip = client_ip(request)
    check_login_throttle(db, email_norm, ip)
    user = db.scalar(select(User).where(User.email == email_norm))
    if not user:
        verify_password_dummy(payload.password)
        record_login_attempt(db, email_norm, ip, success=False)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not verify_password(payload.password, user.password_hash):
        record_login_attempt(db, email_norm, ip, success=False)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    record_login_attempt(db, email_norm, ip, success=True)

    settings = get_settings()
    if settings.owner_email and email_norm == settings.owner_email.strip().lower() and not user.is_owner:
        user.is_owner = True
        user.plan = "owner"
        user.subscription_status = "owner_free"
        db.commit()
        db.refresh(user)

    get_or_create_profile(db, user)
    if getattr(user, "mfa_enabled", False):
        record_audit(db, user.id, "login_mfa_required", ip)
        return {
            "mfa_required": True,
            "mfa_token": create_mfa_challenge_token(user),
            "token_type": "mfa",
            "user": serialize_user(db, user),
        }
    token = create_access_token(user, db, ip, request.headers.get("user-agent", ""))
    set_auth_cookie(response, user, token)
    record_audit(db, user.id, "login_success", ip)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": serialize_user(db, user),
    }


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    get_or_create_profile(db, user)
    return serialize_user(db, user)


@router.post("/logout")
def logout(request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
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
    record_audit(db, user.id, "logout", client_ip(request))
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@router.post("/rotate-extension-key")
def rotate_extension_key(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    raw_ext_key = generate_extension_api_key()
    ext_key_hash = hash_extension_api_key(raw_ext_key)
    user.extension_api_key_hash = ext_key_hash
    user.extension_api_key = extension_key_sentinel(ext_key_hash)
    db.commit()
    record_audit(db, user.id, "extension_key_rotated", client_ip(request))
    return {"extension_api_key": raw_ext_key}


@router.post("/claim-owner")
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
    record_audit(db, user.id, "owner_claimed", client_ip(request))
    return serialize_user(db, user)


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    """Demande de reset : réponse générique toujours 200 (anti-énumération d'emails)."""
    email_norm = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email_norm))
    if user:
        raw_token = create_password_reset_token(db, user)
        record_audit(db, user.id, "password_reset_requested", client_ip(request))
        try:
            send_password_reset_email(user, raw_token)
        except Exception as exc:
            logger.warning("Password reset email failed for user %s: %s", user.id, exc)
    return {"status": "ok", "message": "If this email exists, a reset link has been sent."}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    user = consume_password_reset_token(db, payload.token)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired reset token")
    user.password_hash = hash_password(payload.new_password)
    user.password_version = (getattr(user, "password_version", 0) or 0) + 1
    db.commit()
    record_audit(db, user.id, "password_changed", client_ip(request))
    return {"status": "ok", "message": "Password updated. Please log in again."}


@router.delete("/me")
def delete_account(
    payload: DeleteAccountRequest,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Suppression de compte (RGPD) : mot de passe requis, cascade DB + CV supprimé."""
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid password")
    profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
    cv_path = profile.cv_path if profile else ""
    record_audit(db, user.id, "account_deleted", client_ip(request))
    db.delete(user)
    db.commit()
    if cv_path:
        try:
            delete_cv(cv_path)
        except Exception:
            pass
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return {"status": "deleted"}


@router.post("/verify-email")
def verify_email(payload: VerifyEmailRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, str]:
    user = consume_email_verification_token(db, payload.token)
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")
    user.email_verified = True
    db.commit()
    record_audit(db, user.id, "email_verified", client_ip(request))
    return {"status": "ok", "message": "Email verified."}


@router.post("/resend-verification")
def resend_verification(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    if not getattr(user, "email_verified", False):
        try:
            raw_token = create_email_verification_token(db, user)
            send_verification_email(user, raw_token)
        except Exception as exc:
            logger.warning("Verification resend failed for user %s: %s", user.id, exc)
    return {"status": "ok", "message": "If your email still needs verification, a new link has been sent."}


@router.post("/change-password")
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
    token = create_access_token(user, db, client_ip(request), request.headers.get("user-agent", ""))
    set_auth_cookie(response, user, token)
    record_audit(db, user.id, "password_changed", client_ip(request))
    return {"access_token": token, "token_type": "bearer", "status": "ok"}


@router.post("/change-email")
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
    token = create_access_token(user, db, client_ip(request), request.headers.get("user-agent", ""))
    set_auth_cookie(response, user, token)
    record_audit(db, user.id, "email_changed", client_ip(request))
    try:
        raw_token = create_email_verification_token(db, user)
        send_verification_email(user, raw_token)
    except Exception as exc:
        logger.warning("Verification email after change failed for user %s: %s", user.id, exc)
    return {"access_token": token, "token_type": "bearer", "user": serialize_user(db, user)}


@router.post("/mfa/setup")
def mfa_setup(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    if getattr(user, "mfa_enabled", False):
        raise HTTPException(status_code=400, detail="MFA is already enabled")
    secret = totp_service.generate_secret()
    backup_codes = totp_service.generate_backup_codes(8)
    user.mfa_secret = secret
    user.mfa_last_counter = 0
    user.mfa_backup_code_hashes = [totp_service.hash_backup_code(c) for c in backup_codes]
    db.commit()
    record_audit(db, user.id, "mfa_setup_started", client_ip(request))
    return {
        "secret": secret,
        "otpauth_url": totp_service.otpauth_url(secret, user.email),
        "backup_codes": backup_codes,
    }


@router.post("/mfa/confirm")
def mfa_confirm(payload: MfaCodeRequest, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    if not user.mfa_secret:
        raise HTTPException(status_code=400, detail="Run MFA setup first")
    if not verify_mfa_code(user, payload.code):
        db.rollback()
        raise HTTPException(status_code=400, detail="Invalid authentication code")
    user.mfa_enabled = True
    db.commit()
    record_audit(db, user.id, "mfa_enabled", client_ip(request))
    return {"status": "ok", "message": "MFA enabled."}


@router.post("/mfa/disable")
def mfa_disable(payload: MfaDisableRequest, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid password")
    if not verify_mfa_code(user, payload.code):
        db.rollback()
        raise HTTPException(status_code=400, detail="Invalid authentication code")
    user.mfa_enabled = False
    user.mfa_secret = ""
    user.mfa_last_counter = 0
    user.mfa_backup_code_hashes = []
    db.commit()
    record_audit(db, user.id, "mfa_disabled", client_ip(request))
    return {"status": "ok", "message": "MFA disabled."}


@router.post("/mfa/verify")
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
    ip = client_ip(request)
    if not verify_mfa_code(user, payload.code):
        db.rollback()
        record_login_attempt(db, user.email, ip, success=False)
        raise HTTPException(status_code=401, detail="Invalid authentication code")
    db.commit()
    record_login_attempt(db, user.email, ip, success=True)
    token = create_access_token(user, db, ip, request.headers.get("user-agent", ""))
    set_auth_cookie(response, user, token)
    record_audit(db, user.id, "login_success", ip)
    return {"access_token": token, "token_type": "bearer", "user": serialize_user(db, user)}


@router.get("/sessions")
def list_sessions(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    current_jti = request_jti(request)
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


@router.delete("/sessions/{jti}")
def revoke_session(jti: str, request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    row = db.scalar(select(UserSession).where(UserSession.jti == jti, UserSession.user_id == user.id))
    if not row:
        raise HTTPException(status_code=404, detail="Session not found")
    was_current = jti == request_jti(request)
    revoke_session_by_jti(db, jti)
    record_audit(db, user.id, "session_revoked", client_ip(request))
    if was_current:
        response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return {"status": "revoked"}
