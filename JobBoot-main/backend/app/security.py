"""Sécurité : hachage PBKDF2, JWT, clé d'extension Chrome, et gestion des quotas/owner bypass."""

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Cookie, Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditEvent, EmailVerificationToken, LoginAttempt, PasswordResetToken, UsageEvent, User, UserSession
from app.settings import PLAN_CONFIGS, get_settings

_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256$200000${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iters_str, salt, expected_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            int(iters_str),
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def generate_extension_api_key() -> str:
    return f"jb_ext_{secrets.token_urlsafe(28)}"


def hash_extension_api_key(raw_key: str) -> str:
    """Hash SHA-256 d'une cle d'extension : seule cette valeur est stockee en base."""
    return hashlib.sha256(raw_key.strip().encode("utf-8")).hexdigest()


def extension_key_sentinel(key_hash: str) -> str:
    """Valeur stockee dans l'ancienne colonne unique (jamais utilisable comme cle)."""
    return f"hashed:{key_hash[:24]}"


def extension_key_hint(key_hash: str | None, legacy_raw: str = "") -> str:
    """Indice affiche dans l'UI (dernieres caracteres du hash, jamais la cle)."""
    if key_hash:
        return f"jb_ext_…{key_hash[-4:]}"
    if legacy_raw.startswith("jb_ext_"):
        return f"jb_ext_…{legacy_raw[-4:]}"
    return ""


def find_user_by_extension_key(db: Session, raw_key: str) -> User | None:
    """Resout une cle d'extension : hash d'abord, fallback legacy clair + migration paresseuse."""
    cleaned = raw_key.strip()
    if not cleaned:
        return None
    user = db.scalar(
        select(User).where(User.extension_api_key_hash == hash_extension_api_key(cleaned))
    )
    if user:
        return user
    # Legacy : comptes crees avant le hashing (cle en clair encore en base).
    user = db.scalar(select(User).where(User.extension_api_key == cleaned))
    if user and cleaned.startswith("jb_ext_"):
        digest = hash_extension_api_key(cleaned)
        user.extension_api_key_hash = digest
        user.extension_api_key = extension_key_sentinel(digest)
        db.commit()
    return user


_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(24))


def verify_password_dummy(password: str) -> None:
    """Verification factice (timing anti-enumeration pour les emails inconnus)."""
    verify_password(password, _DUMMY_PASSWORD_HASH)


def record_audit(db: Session, user_id: int | None, event_type: str, ip: str = "", detail: str = "") -> None:
    """Ecrit un evenement d'audit. Best-effort : n'echoue jamais le flux metier."""
    try:
        db.add(AuditEvent(user_id=user_id, event_type=event_type, ip=ip or "", detail=detail[:500]))
        db.commit()
    except Exception:
        db.rollback()


def _login_window_start(window_minutes: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(minutes=window_minutes)


def check_login_throttle(db: Session, email: str, ip: str) -> None:
    """429 si trop d'echecs recents pour cet email ou cette IP."""
    settings = get_settings()
    since = _login_window_start(int(getattr(settings, "login_window_minutes", 15) or 15))
    max_email = int(getattr(settings, "login_max_failures_per_email", 10) or 10)
    max_ip = int(getattr(settings, "login_max_failures_per_ip", 30) or 30)

    def _failures(column: Any, value: str) -> int:
        return int(
            db.scalar(
                select(func.count(LoginAttempt.id)).where(
                    LoginAttempt.success.is_(False),
                    LoginAttempt.created_at >= since,
                    column == value,
                )
            )
            or 0
        )

    if max_email > 0 and _failures(LoginAttempt.email, email) >= max_email:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts for this account. Try again later.",
            headers={"Retry-After": str(int(getattr(settings, "login_window_minutes", 15) or 15) * 60)},
        )
    if max_ip > 0 and ip and _failures(LoginAttempt.ip, ip) >= max_ip:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts from this network. Try again later.",
            headers={"Retry-After": str(int(getattr(settings, "login_window_minutes", 15) or 15) * 60)},
        )


def record_login_attempt(db: Session, email: str, ip: str, success: bool) -> None:
    """Enregistre une tentative + purge opportuniste au-dela de 24 h."""
    try:
        db.add(LoginAttempt(email=email, ip=ip or "", success=success))
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        db.execute(LoginAttempt.__table__.delete().where(LoginAttempt.created_at < cutoff))
        db.commit()
    except Exception:
        db.rollback()


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_password_reset_token(db: Session, user: User, ttl_hours: int = 1) -> str:
    """Crée un jeton de reset (clair retourné une seule fois, hash stocké en base)."""
    raw_token = secrets.token_urlsafe(32)
    # Invalide les anciens jetons non utilisés de cet utilisateur
    db.execute(
        PasswordResetToken.__table__.update()
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=datetime.now(timezone.utc))
    )
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=_hash_reset_token(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=ttl_hours),
        )
    )
    db.commit()
    return raw_token


def consume_password_reset_token(db: Session, raw_token: str) -> User | None:
    """Valide et consomme un jeton (usage unique, non expiré). Retourne l'utilisateur ou None."""
    token_row = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == _hash_reset_token(raw_token))
    )
    if not token_row or token_row.used_at is not None:
        return None
    now = datetime.now(timezone.utc)
    expires_at = token_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        return None
    token_row.used_at = now
    user = db.get(User, token_row.user_id)
    db.commit()
    return user


def create_email_verification_token(db: Session, user: User, ttl_hours: int = 24) -> str:
    """Cree un token de verification d'email (hash SHA-256 stocke, 24 h, usage unique)."""
    now = datetime.now(timezone.utc)
    db.execute(
        EmailVerificationToken.__table__.update()
        .where(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw_token = secrets.token_urlsafe(32)
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(),
            expires_at=now + timedelta(hours=ttl_hours),
        )
    )
    db.commit()
    return raw_token


def consume_email_verification_token(db: Session, raw_token: str) -> User | None:
    """Valide (et consume) un token de verification. Retourne l'utilisateur ou None."""
    token_hash = hashlib.sha256((raw_token or "").strip().encode("utf-8")).hexdigest()
    row = db.scalar(select(EmailVerificationToken).where(EmailVerificationToken.token_hash == token_hash))
    if not row or row.used_at is not None:
        return None
    now = datetime.now(timezone.utc)
    expires_at = row.expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at is not None and now > expires_at:
        return None
    row.used_at = now
    user = db.get(User, row.user_id)
    db.commit()
    return user


def _encode_token(user: User, token_type: str, expires_delta: timedelta, jti: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "plan": user.plan,
        "is_owner": user.is_owner,
        "pv": getattr(user, "password_version", 0) or 0,
        "typ": token_type,
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, settings.resolved_jwt_secret(), algorithm=settings.jwt_algorithm)


def create_access_token(user: User, db: Session | None = None, ip: str = "", user_agent: str = "") -> str:
    """Token d'acces (typ=access) avec jti. Si db est fourni, une session revocable est enregistree."""
    settings = get_settings()
    jti = uuid.uuid4().hex
    token = _encode_token(user, "access", timedelta(hours=settings.jwt_expire_hours), jti)
    if db is not None:
        try:
            db.add(
                UserSession(
                    jti=jti,
                    user_id=user.id,
                    ip=ip or "",
                    user_agent=(user_agent or "")[:255],
                )
            )
            db.commit()
        except Exception:
            db.rollback()
    return token


def create_mfa_challenge_token(user: User) -> str:
    """Jetion court (5 min) pour l'etape MFA du login : jamais accepte comme token d'acces."""
    return _encode_token(user, "mfa", timedelta(minutes=5), uuid.uuid4().hex)


def revoke_session_by_jti(db: Session, jti: str) -> None:
    row = db.scalar(select(UserSession).where(UserSession.jti == jti)) if jti else None
    if row and not row.revoked_at:
        row.revoked_at = datetime.now(timezone.utc)
        db.commit()


def revoke_all_sessions(db: Session, user_id: int, except_jti: str = "") -> None:
    rows = db.scalars(
        select(UserSession).where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )
    ).all()
    now = datetime.now(timezone.utc)
    for row in rows:
        if except_jti and row.jti == except_jti:
            continue
        row.revoked_at = now
    db.commit()


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.resolved_jwt_secret(),
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc


def effective_plan(user: User) -> str:
    if user.is_owner:
        return "owner"
    return user.plan if user.plan in PLAN_CONFIGS else "free"


AUTH_COOKIE_NAME = "jb_access_token"


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    jb_access_token: str | None = Cookie(default=None, alias=AUTH_COOKIE_NAME),
    x_extension_key: str | None = Header(default=None, alias="X-Extension-Key"),
    db: Session = Depends(get_db),
) -> User:
    if x_extension_key:
        user = find_user_by_extension_key(db, x_extension_key)
        if user:
            return user
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid extension API key",
        )

    # Priorité au Bearer (clients API/extension) ; cookie httpOnly en fallback (frontend web).
    # Un Bearer présent mais invalide ne retombe jamais sur le cookie.
    token = credentials.credentials if credentials and credentials.credentials else jb_access_token
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    payload = decode_access_token(token)
    sub = payload.get("sub")
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        )
    try:
        user_id = int(sub)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from None
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    # Révocation des sessions antérieures à un reset de mot de passe
    pv = payload.get("pv")
    if pv is not None and int(pv) != (getattr(user, "password_version", 0) or 0):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session revoked (password changed)",
        )
    # Les jetons MFA (etape login) ne sont jamais des tokens d'acces.
    if payload.get("typ") not in (None, "access"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        )
    # Session revocable : enforcee uniquement si une ligne session existe pour ce jti
    # (les tokens legacy sans session restent acceptes jusqu'a expiration).
    jti = payload.get("jti")
    if jti:
        try:
            session_row = db.scalar(select(UserSession).where(UserSession.jti == str(jti)))
        except Exception:
            session_row = None
        if session_row is not None:
            if session_row.revoked_at is not None or session_row.user_id != user.id:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Session revoked",
                )
            try:
                last_seen = session_row.last_seen_at
                if last_seen is not None:
                    if last_seen.tzinfo is None:
                        last_seen = last_seen.replace(tzinfo=timezone.utc)
                    if datetime.now(timezone.utc) - last_seen > timedelta(minutes=5):
                        session_row.last_seen_at = datetime.now(timezone.utc)
                        db.commit()
            except Exception:
                db.rollback()
    return user


def require_owner(user: User = Depends(get_current_user)) -> User:
    if not user.is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner privileges required",
        )
    return user


def _period_for_event(event_type: str) -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    if event_type in {"scrape", "email_apply"}:
        return now.strftime("%Y-%m-%d"), f"{event_type}s_per_day"
    if event_type == "ai_tailor":
        return now.strftime("%Y-%m"), "ai_tailorings_per_month"
    return now.strftime("%Y-%m"), "extension_autofills_per_month"


def get_usage_summary(db: Session, user: User) -> dict[str, Any]:
    plan_key = effective_plan(user)
    limits = PLAN_CONFIGS[plan_key]
    now = datetime.now(timezone.utc)
    day_key = now.strftime("%Y-%m-%d")
    month_key = now.strftime("%Y-%m")

    # Un seul GROUP BY au lieu de 4 COUNT separes (requete chaude de /api/auth/me).
    rows = db.execute(
        select(UsageEvent.event_type, UsageEvent.period_key, func.count(UsageEvent.id))
        .where(
            UsageEvent.user_id == user.id,
            UsageEvent.period_key.in_([day_key, month_key]),
        )
        .group_by(UsageEvent.event_type, UsageEvent.period_key)
    ).all()
    counts = {(evt, pk): int(c) for evt, pk, c in rows}

    return {
        "plan": plan_key,
        "is_owner": user.is_owner,
        "unlimited": bool(limits["unlimited"]),
        "used": {
            "ai_tailorings_this_month": counts.get(("ai_tailor", month_key), 0),
            "scrapes_today": counts.get(("scrape", day_key), 0),
            "email_applies_today": counts.get(("email_apply", day_key), 0),
            "extension_autofills_this_month": counts.get(("extension_autofill", month_key), 0),
        },
        "limits": {
            "ai_tailorings_per_month": limits["ai_tailorings_per_month"],
            "scrapes_per_day": limits["scrapes_per_day"],
            "email_applies_per_day": limits["email_applies_per_day"],
            "extension_autofills_per_month": limits["extension_autofills_per_month"],
            "max_tracked_jobs": limits["max_tracked_jobs"],
        },
    }


def check_and_consume_quota(db: Session, user: User, event_type: str) -> None:
    """
    Vérifie le quota de l'utilisateur et incrémente le compteur.
    Le propriétaire (`is_owner=True`) contourne toujours les limites gratuitement.
    """
    period_key, limit_field = _period_for_event(event_type)
    if not user.is_owner:
        plan_cfg = PLAN_CONFIGS[effective_plan(user)]
        limit = int(plan_cfg[limit_field])
        used = int(
            db.scalar(
                select(func.count(UsageEvent.id)).where(
                    UsageEvent.user_id == user.id,
                    UsageEvent.event_type == event_type,
                    UsageEvent.period_key == period_key,
                )
            )
            or 0
        )
        if used >= limit:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={
                    "code": "QUOTA_EXCEEDED",
                    "event_type": event_type,
                    "used": used,
                    "limit": limit,
                    "plan": effective_plan(user),
                },
            )

    db.add(UsageEvent(user_id=user.id, event_type=event_type, period_key=period_key))
    db.commit()
