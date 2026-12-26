"""Modèles SQLAlchemy multi-tenant pour JobBoot SaaS."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    password_version: Mapped[int] = mapped_column(Integer, default=0)
    full_name: Mapped[str] = mapped_column(String(255), default="")
    is_owner: Mapped[bool] = mapped_column(Boolean, default=False)
    plan: Mapped[str] = mapped_column(String(32), default="free")  # free | pro | turbo | owner
    subscription_status: Mapped[str] = mapped_column(String(32), default="active")
    stripe_customer_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    extension_api_key: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    # Hash SHA-256 de la cle d'extension : la cle en clair n'est jamais stockee
    # en base (retournee une seule fois a la creation/rotation).
    # La colonne legacy `extension_api_key` ne contient plus qu'un sentinel
    # "hashed:<prefixe du hash>" pour les comptes migres.
    extension_api_key_hash: Mapped[str | None] = mapped_column(String(64), unique=True, index=True, nullable=True)
    preferred_lang: Mapped[str] = mapped_column(String(8), default="fr")
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_secret: Mapped[str] = mapped_column(String(64), default="")
    mfa_last_counter: Mapped[int] = mapped_column(Integer, default=0)
    mfa_backup_code_hashes: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    profile: Mapped["CandidateProfile"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    jobs: Mapped[list["JobOfferRecord"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    applications: Mapped[list["ApplicationRecord"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    phone: Mapped[str] = mapped_column(String(64), default="")
    location: Mapped[str] = mapped_column(String(128), default="Île-de-France")
    linkedin_url: Mapped[str] = mapped_column(String(255), default="")
    portfolio_url: Mapped[str] = mapped_column(String(255), default="")
    school: Mapped[str] = mapped_column(String(128), default="")
    education_level: Mapped[str] = mapped_column(String(128), default="Bac+3")
    study_rhythm: Mapped[str] = mapped_column(String(128), default="Tous rythmes acceptés")
    availability_date: Mapped[str] = mapped_column(String(64), default="")
    contract_duration: Mapped[str] = mapped_column(String(64), default="12 à 24 mois")
    work_authorization: Mapped[str] = mapped_column(String(128), default="Autorisé à travailler en France / UE")

    cv_filename: Mapped[str] = mapped_column(String(255), default="")
    cv_path: Mapped[str] = mapped_column(String(512), default="")
    cv_text: Mapped[str] = mapped_column(Text, default="")
    cv_stack: Mapped[list[str]] = mapped_column(JSON, default=list)

    target_roles: Mapped[list[str]] = mapped_column(JSON, default=list)
    level: Mapped[str] = mapped_column(String(32), default="alternant")
    contract_types: Mapped[list[str]] = mapped_column(JSON, default=lambda: ["Alternance"])
    positive_keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    negative_keywords: Mapped[list[str]] = mapped_column(JSON, default=list)
    target_companies: Mapped[list[str]] = mapped_column(JSON, default=list)
    secondary_companies: Mapped[list[str]] = mapped_column(JSON, default=list)
    excluded_companies: Mapped[list[str]] = mapped_column(JSON, default=list)
    min_score: Mapped[int] = mapped_column(Integer, default=45)
    salary_min: Mapped[int] = mapped_column(Integer, default=0)
    ignore_non_alternance: Mapped[bool] = mapped_column(Boolean, default=True)
    daily_digest_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    instant_alerts_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    alert_min_score: Mapped[int] = mapped_column(Integer, default=80)
    alert_webhook_url: Mapped[str] = mapped_column(String(512), default="")
    telegram_chat_id: Mapped[str] = mapped_column(String(64), default="")
    custom_qa: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user: Mapped["User"] = relationship(back_populates="profile")


class JobOfferRecord(Base):
    __tablename__ = "job_offers"
    __table_args__ = (
        UniqueConstraint("user_id", "offer_hash", name="uq_user_offer_hash"),
        Index("idx_jobs_user_score_created", "user_id", "score", "created_at"),
        Index("idx_jobs_user_closed_created", "user_id", "is_closed", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    offer_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    titre: Mapped[str] = mapped_column(String(255), nullable=False)
    entreprise: Mapped[str] = mapped_column(String(255), default="")
    localisation: Mapped[str] = mapped_column(String(255), default="")
    salaire: Mapped[str] = mapped_column(String(128), default="")
    date_publication: Mapped[str] = mapped_column(String(64), default="")
    url: Mapped[str] = mapped_column(String(1024), default="")
    apply_url: Mapped[str] = mapped_column(String(1024), default="")
    recruiter_email: Mapped[str] = mapped_column(String(255), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    type_contrat: Mapped[str] = mapped_column(String(128), default="")
    source: Mapped[str] = mapped_column(String(64), default="")
    stack_detectee: Mapped[list[str]] = mapped_column(JSON, default=list)
    score: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    score_breakdown: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    is_new: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped["User"] = relationship(back_populates="jobs")


class ApplicationRecord(Base):
    __tablename__ = "applications"
    __table_args__ = (Index("idx_apps_user_updated", "user_id", "updated_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[int | None] = mapped_column(ForeignKey("job_offers.id", ondelete="SET NULL"), nullable=True)
    offer_hash: Mapped[str] = mapped_column(String(64), index=True, default="")
    titre: Mapped[str] = mapped_column(String(255), nullable=False)
    entreprise: Mapped[str] = mapped_column(String(255), default="")
    url: Mapped[str] = mapped_column(String(1024), default="")
    channel: Mapped[str] = mapped_column(String(32), default="extension")  # extension | email | manual
    status: Mapped[str] = mapped_column(String(32), default="saved")  # saved | queued | applied | interview | offer | rejected
    cover_letter: Mapped[str] = mapped_column(Text, default="")
    answers: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    user: Mapped["User"] = relationship(back_populates="applications")


class UsageEvent(Base):
    __tablename__ = "usage_events"
    __table_args__ = (Index("idx_usage_user_event_period", "user_id", "event_type", "period_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    period_key: Mapped[str] = mapped_column(String(16), index=True)  # YYYY-MM or YYYY-MM-DD
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PasswordResetToken(Base):
    """Jetons de réinitialisation de mot de passe (stockés hashés, usage unique, expiration 1 h)."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ScrapeRun(Base):
    __tablename__ = "scrape_runs"
    __table_args__ = (Index("idx_runs_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(32), default="completed")
    total_raw: Mapped[int] = mapped_column(Integer, default=0)
    total_saved: Mapped[int] = mapped_column(Integer, default=0)
    stats: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    errors: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LoginAttempt(Base):
    """Tentatives de login (throttling par email/IP, persistant multi-replicas)."""

    __tablename__ = "login_attempts"
    __table_args__ = (
        Index("idx_login_attempts_email_created", "email", "created_at"),
        Index("idx_login_attempts_ip_created", "ip", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), index=True, default="")
    ip: Mapped[str] = mapped_column(String(64), index=True, default="")
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AuditEvent(Base):
    """Journal d'audit des evenements sensibles (login, reset, plan, rotation de cle...)."""

    __tablename__ = "audit_events"
    __table_args__ = (Index("idx_audit_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    ip: Mapped[str] = mapped_column(String(64), default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class UserSession(Base):
    """Session web/emission de JWT : revocable par appareil (logout reel, liste des appareils)."""

    __tablename__ = "user_sessions"
    __table_args__ = (Index("idx_sessions_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    ip: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmailVerificationToken(Base):
    """Token de verification d'email : hash SHA-256, usage unique, expire 24 h."""

    __tablename__ = "email_verification_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TailorCache(Base):
    """Cache des generations IA tailor : meme (job, questions, profil) = pas de re-consommation de quota."""

    __tablename__ = "tailor_cache"
    __table_args__ = (Index("idx_tailor_cache_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    job_id: Mapped[int] = mapped_column(Integer, index=True, default=0)
    cache_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
