"""
Pont entre le moteur `job_scraper/` et la base multi-tenant du SaaS.
"""

import os
import sys
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CandidateProfile, JobOfferRecord, ScrapeRun, User
from app.settings import PROJECT_ROOT

JOB_SCRAPER_DIR = os.path.join(PROJECT_ROOT, "job_scraper")
if JOB_SCRAPER_DIR not in sys.path:
    sys.path.insert(0, JOB_SCRAPER_DIR)

from config import CVData, SearchContext, extract_cv_from_bytes, parse_context_dict  # noqa: E402
from deduplication import _offer_hash  # noqa: E402
from scoring import explain_score  # noqa: E402
from scrapers.base import JobOffer  # noqa: E402
from utils import canonicalize_url  # noqa: E402


def parse_uploaded_cv(pdf_bytes: bytes) -> CVData:
    """Extrait les données structurées d'un PDF uploadé par l'utilisateur."""
    return extract_cv_from_bytes(pdf_bytes)


def profile_to_cv_and_context(user: User, profile: CandidateProfile) -> tuple[CVData, SearchContext]:
    """Convertit un profil SaaS en (CVData, SearchContext) pour le moteur de scraping."""
    cv = CVData(
        nom=user.full_name or "",
        stack_technique=list(profile.cv_stack or []),
        texte_brut=profile.cv_text or "",
    )
    ctx = SearchContext(
        poste_cible=(profile.target_roles or ["Assistant Chef de Projet IT"])[0],
        postes_cibles=list(profile.target_roles or ["Assistant Chef de Projet IT"]),
        niveau=profile.level or "alternant",
        localisation=profile.location or "France",
        salaire_min=int(profile.salary_min or 0),
        type_contrat=list(profile.contract_types or ["Alternance"]),
        mots_cles_positifs=list(profile.positive_keywords or []),
        mots_cles_negatifs=list(profile.negative_keywords or []),
        entreprises_cibles=list(profile.target_companies or []),
        entreprises_secondaires=list(profile.secondary_companies or []),
        exclure_entreprises=list(profile.excluded_companies or []),
        score_minimum=int(profile.min_score or 40),
        ignorer_offres_sans_mention_alternance=bool(profile.ignore_non_alternance),
    )
    return cv, ctx


def apply_context_dict_to_profile(profile: CandidateProfile, raw: dict[str, Any]) -> None:
    """Importe un dictionnaire `context.json` dans un `CandidateProfile`."""
    ctx = parse_context_dict(raw)
    profile.target_roles = ctx.postes_cibles
    profile.level = ctx.niveau
    profile.location = ctx.localisation
    profile.salary_min = ctx.salaire_min
    profile.contract_types = ctx.type_contrat
    profile.positive_keywords = ctx.mots_cles_positifs
    profile.negative_keywords = ctx.mots_cles_negatifs
    profile.target_companies = ctx.entreprises_cibles
    profile.secondary_companies = ctx.entreprises_secondaires
    profile.excluded_companies = ctx.exclure_entreprises
    profile.min_score = ctx.score_minimum
    profile.ignore_non_alternance = ctx.ignorer_offres_sans_mention_alternance

    candidat = raw.get("candidat") if isinstance(raw.get("candidat"), dict) else {}
    formation = raw.get("formation") if isinstance(raw.get("formation"), dict) else {}
    recherche = raw.get("recherche") if isinstance(raw.get("recherche"), dict) else {}

    if candidat.get("telephone"):
        profile.phone = str(candidat["telephone"])
    if candidat.get("linkedin"):
        profile.linkedin_url = str(candidat["linkedin"])
    if formation.get("ecole"):
        profile.school = str(formation["ecole"])
    if formation.get("niveau"):
        profile.education_level = str(formation["niveau"])
    if recherche.get("disponibilite"):
        profile.availability_date = str(recherche["disponibilite"])
    if recherche.get("duree_contrat_visee"):
        profile.contract_duration = str(recherche["duree_contrat_visee"])
    if recherche.get("rythme_alternance_accepte"):
        profile.study_rhythm = str(recherche["rythme_alternance_accepte"])


def persist_scored_offers(
    db: Session,
    user: User,
    profile: CandidateProfile,
    offers: list[JobOffer],
) -> int:
    """Enregistre ou met à jour les offres dans `job_offers` pour cet utilisateur."""
    cv, ctx = profile_to_cv_and_context(user, profile)
    now = datetime.now(timezone.utc)
    saved_new = 0

    for offer in offers:
        offer.url = canonicalize_url(offer.url) or offer.url
        score, breakdown = explain_score(offer, cv, ctx)
        offer.score = score
        if score < ctx.score_minimum:
            continue

        h = _offer_hash(offer)
        existing = db.scalar(
            select(JobOfferRecord).where(
                JobOfferRecord.user_id == user.id,
                JobOfferRecord.offer_hash == h,
            )
        )
        if existing:
            existing.score = max(existing.score, score)
            existing.score_breakdown = breakdown
            existing.stack_detectee = list(offer.stack_detectee or [])
            if len(offer.description or "") > len(existing.description or ""):
                existing.description = offer.description
            if offer.recruiter_email and not existing.recruiter_email:
                existing.recruiter_email = offer.recruiter_email
            existing.last_seen_at = now
        else:
            rec = JobOfferRecord(
                user_id=user.id,
                offer_hash=h,
                titre=offer.titre,
                entreprise=offer.entreprise,
                localisation=offer.localisation,
                salaire=offer.salaire,
                date_publication=offer.date_publication,
                url=offer.url,
                apply_url=offer.apply_url or offer.url,
                recruiter_email=offer.recruiter_email,
                description=offer.description,
                type_contrat=offer.type_contrat,
                source=offer.source,
                stack_detectee=list(offer.stack_detectee or []),
                score=score,
                score_breakdown=breakdown,
                is_new=True,
                created_at=now,
                last_seen_at=now,
            )
            db.add(rec)
            saved_new += 1

    db.commit()
    return saved_new


def run_discovery_for_user(
    db: Session,
    user: User,
    profile: CandidateProfile,
    max_queries: int = 3,
    sources_override: dict[str, bool] | None = None,
    existing_run: ScrapeRun | None = None,
) -> ScrapeRun:
    """Exécute un run de découverte d'offres pour l'utilisateur et stocke le résultat."""
    cv, ctx = profile_to_cv_and_context(user, profile)
    if sources_override is not None:
        ctx.sources_scraping = sources_override

    if existing_run is not None:
        run = existing_run
        run.status = "running"
        db.commit()
        db.refresh(run)
    else:
        run = ScrapeRun(user_id=user.id, status="running")
        db.add(run)
        db.commit()
        db.refresh(run)

    try:
        from main import run_pipeline

        offers, stats, errors, total_raw = run_pipeline(
            cv,
            ctx,
            max_queries=max_queries,
            enrich_descriptions=True,
        )
        saved_new = persist_scored_offers(db, user, profile, offers)
        run.status = "completed"
        run.total_raw = total_raw
        run.total_saved = saved_new
        run.stats = stats
        run.errors = errors
    except Exception as exc:
        run.status = "failed"
        run.errors = [str(exc)]

    run.finished_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(run)
    return run
