"""Configuration centrale du SaaS JobBoot (Pydantic Settings)."""

import os
import secrets
from functools import lru_cache
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)


def _load_or_create_dev_secret() -> str:
    secret_file = os.path.join(BACKEND_DIR, ".dev_jwt_secret")
    if os.path.isfile(secret_file):
        with open(secret_file, encoding="utf-8") as fh:
            val = fh.read().strip()
            if val:
                return val
    val = secrets.token_urlsafe(48)
    try:
        with open(secret_file, "w", encoding="utf-8") as fh:
            fh.write(val)
    except OSError:
        pass
    return val


PLAN_CONFIGS: dict[str, dict[str, Any]] = {
    "free": {
        "name_fr": "Gratuit",
        "name_en": "Free",
        "price_eur": 0,
        "annual_price_eur": 0,
        "ai_tailorings_per_month": 5,
        "scrapes_per_day": 1,
        "email_applies_per_day": 0,
        "extension_autofills_per_month": 10,
        "max_tracked_jobs": 25,
        "unlimited": False,
    },
    "pro": {
        "name_fr": "Pro",
        "name_en": "Pro",
        "price_eur": 19,
        "annual_price_eur": 180,
        "ai_tailorings_per_month": 100,
        "scrapes_per_day": 10,
        "email_applies_per_day": 10,
        "extension_autofills_per_month": 300,
        "max_tracked_jobs": 500,
        "unlimited": False,
    },
    "turbo": {
        "name_fr": "Turbo Auto-Apply",
        "name_en": "Turbo Auto-Apply",
        "price_eur": 39,
        "annual_price_eur": 372,
        # Fair-use caps protect unit economics against automated abuse while remaining effectively unlimited for human job hunts.
        "ai_tailorings_per_month": 1_000,
        "scrapes_per_day": 50,
        "email_applies_per_day": 30,
        "extension_autofills_per_month": 5_000,
        "max_tracked_jobs": 5_000,
        "unlimited": True,
    },
    "owner": {
        "name_fr": "Fondateur (Gratuit Illimité)",
        "name_en": "Owner (Free Unlimited)",
        "price_eur": 0,
        "annual_price_eur": 0,
        "ai_tailorings_per_month": 999_999,
        "scrapes_per_day": 999_999,
        "email_applies_per_day": 999_999,
        "extension_autofills_per_month": 999_999,
        "max_tracked_jobs": 999_999,
        "unlimited": True,
    },
}


def _is_placeholder_secret(value: str) -> bool:
    v = (value or "").strip().lower()
    if not v:
        return True
    if "change-me" in v or v.startswith("your-"):
        return True
    return "@example.com" in v


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=os.path.join(BACKEND_DIR, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "JobBoot SaaS"
    environment: str = "development"
    database_url: str = f"sqlite:///{os.path.join(BACKEND_DIR, 'jobboot_saas.db').replace(chr(92), '/')}"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 168

    # Owner / Admin Free-Bypass
    owner_email: str = ""
    owner_bootstrap_secret: str = ""

    # AI Providers
    ai_provider: str = "auto"  # auto | gemini | openai | template
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    # Stripe Billing
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_pro: str = ""
    stripe_price_turbo: str = ""
    stripe_price_pro_annual: str = ""
    stripe_price_turbo_annual: str = ""

    # Email Apply (SMTP)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    email_apply_dry_run: bool = True

    # Scaling / Cache
    redis_url: str = ""
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    frontend_url: str = "http://localhost:3000"
    cookie_samesite: str = "lax"  # "none" si frontend et backend sont sur des domaines différents (ex: Vercel + Koyeb/Render)
    sentry_dsn: str = ""
    # N'activer que si le backend est uniquement joignable via un reverse-proxy de confiance (nginx) :
    # sinon un client direct peut usurper X-Forwarded-For pour contourner le rate-limit par IP.
    trust_proxy_headers: bool = False
    upload_dir: str = os.path.join(BACKEND_DIR, "uploads")
    # Stockage objet des CV (S3/MinIO) : si s3_bucket est vide, fallback disque local (dev).
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = "eu-west-3"
    rate_limit_requests_per_minute: int = 120
    # Throttling login (echecs) par email / par IP, fenetre glissante.
    login_max_failures_per_email: int = 10
    login_max_failures_per_ip: int = 30
    login_window_minutes: int = 15

    def resolved_jwt_secret(self) -> str:
        secret = (self.jwt_secret or "").strip()
        if secret and not _is_placeholder_secret(secret):
            return secret
        if self.environment == "production":
            raise RuntimeError(
                "JWT_SECRET must be set to a strong, unique value in production "
                "(placeholder/default values are rejected)"
            )
        return _load_or_create_dev_secret()

    def validate_production_secrets(self) -> None:
        if self.environment != "production":
            return
        self.resolved_jwt_secret()
        if self.owner_email and _is_placeholder_secret(self.owner_email):
            raise RuntimeError(
                "OWNER_EMAIL must be a real email address in production "
                "(placeholder/default values are rejected)"
            )
        if self.owner_bootstrap_secret and _is_placeholder_secret(self.owner_bootstrap_secret):
            raise RuntimeError(
                "OWNER_BOOTSTRAP_SECRET must be set to a strong, unique value in production "
                "(placeholder/default values are rejected)"
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
