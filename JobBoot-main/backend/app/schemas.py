"""Schémas Pydantic v2 pour l'API JobBoot SaaS."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator


def _validate_password_strength(value: str) -> str:
    """Politique mot de passe : >= 10 caracteres, au moins une lettre et un chiffre."""
    if len(value) < 10:
        raise ValueError("Password must be at least 10 characters long")
    if not any(c.isalpha() for c in value):
        raise ValueError("Password must contain at least one letter")
    if not any(c.isdigit() for c in value):
        raise ValueError("Password must contain at least one digit")
    return value


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(default="", max_length=255)
    preferred_lang: str = Field(default="fr", pattern="^(fr|en)$")

    @field_validator("password")
    @classmethod
    def _password_strength(cls, v: str) -> str:
        return _validate_password_strength(v)


class LoginRequest(BaseModel):
    email: str
    password: str


class ClaimOwnerRequest(BaseModel):
    bootstrap_secret: str


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=255)
    new_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _password_strength(cls, v: str) -> str:
        return _validate_password_strength(v)


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=255)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _password_strength(cls, v: str) -> str:
        return _validate_password_strength(v)


class ChangeEmailRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    new_email: str = Field(min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class MfaCodeRequest(BaseModel):
    code: str = Field(min_length=4, max_length=64)


class MfaVerifyRequest(BaseModel):
    mfa_token: str = Field(min_length=10, max_length=4096)
    code: str = Field(min_length=4, max_length=64)


class MfaDisableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    code: str = Field(min_length=4, max_length=64)


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = None
    preferred_lang: str | None = Field(default=None, pattern="^(fr|en)$")
    phone: str | None = None
    location: str | None = None
    linkedin_url: str | None = None
    portfolio_url: str | None = None
    school: str | None = None
    education_level: str | None = None
    study_rhythm: str | None = None
    availability_date: str | None = None
    contract_duration: str | None = None
    work_authorization: str | None = None
    target_roles: list[str] | None = None
    level: str | None = None
    contract_types: list[str] | None = None
    positive_keywords: list[str] | None = None
    negative_keywords: list[str] | None = None
    target_companies: list[str] | None = None
    secondary_companies: list[str] | None = None
    excluded_companies: list[str] | None = None
    min_score: int | None = Field(default=None, ge=0, le=100)
    salary_min: int | None = Field(default=None, ge=0)
    ignore_non_alternance: bool | None = None
    daily_digest_enabled: bool | None = None
    instant_alerts_enabled: bool | None = None
    alert_min_score: int | None = Field(default=None, ge=0, le=100)
    alert_webhook_url: str | None = Field(default=None, max_length=512)
    telegram_chat_id: str | None = Field(default=None, max_length=64)
    custom_qa: dict[str, Any] | None = None

    @field_validator("alert_webhook_url")
    @classmethod
    def _validate_webhook_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        if cleaned and not cleaned.startswith("https://"):
            raise ValueError("Webhook URL must start with https://")
        return cleaned


class DiscoverRequest(BaseModel):
    max_queries: int = Field(default=3, ge=1, le=15)
    sources: dict[str, bool] | None = None


class TailorRequest(BaseModel):
    questions: list[str] = Field(default_factory=list)
    lang: str = Field(default="fr", pattern="^(fr|en)$")


class PublicMatchCheckRequest(BaseModel):
    cv_text: str = Field(min_length=10, max_length=8000)
    job_description: str = Field(min_length=10, max_length=8000)
    lang: str = Field(default="fr", pattern="^(fr|en)$")


class EmailApplyRequest(BaseModel):
    to_email: str = Field(min_length=5, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    subject: str | None = None
    body: str | None = None
    lang: str = Field(default="fr", pattern="^(fr|en)$")
    dry_run: bool | None = None
    use_tailored_cv: bool = False


class ApplicationCreateRequest(BaseModel):
    job_id: int | None = None
    titre: str = Field(min_length=1, max_length=255)
    entreprise: str = Field(default="", max_length=255)
    url: str = Field(default="", max_length=1024)
    channel: str = Field(default="manual", pattern="^(extension|email|manual)$")
    status: str = Field(default="saved", pattern="^(saved|queued|applied|interview|offer|rejected)$")
    cover_letter: str = ""
    answers: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""


class ApplicationUpdateRequest(BaseModel):
    status: str | None = Field(default=None, pattern="^(saved|queued|applied|interview|offer|rejected)$")
    cover_letter: str | None = None
    answers: dict[str, Any] | None = None
    notes: str | None = None


class CheckoutRequest(BaseModel):
    plan: str = Field(pattern="^(pro|turbo)$")
    billing_cycle: str = Field(default="monthly", pattern="^(monthly|annual)$")


class ExtensionAutofillRequest(BaseModel):
    page_url: str = ""
    job_title: str = ""
    company: str = ""
    description: str = ""
    fields: list[str] = Field(default_factory=list)
    lang: str = Field(default="fr", pattern="^(fr|en)$")


class ExtensionLogRequest(BaseModel):
    page_url: str
    job_title: str
    company: str = ""
    channel: str = "extension"
    status: str = "applied"
    answers: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""


class AdminPlanUpdateRequest(BaseModel):
    plan: str = Field(pattern="^(free|pro|turbo|owner)$")
    is_owner: bool | None = None


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    is_owner: bool
    plan: str
    subscription_status: str
    extension_api_key: str
    extension_api_key_hint: str = ""
    email_verified: bool = False
    mfa_enabled: bool = False
    preferred_lang: str
    created_at: datetime
