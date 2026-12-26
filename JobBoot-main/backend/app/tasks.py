"""Celery tasks for JobBoot background work (discovery scraping)."""

from sqlalchemy import select

from app.celery_app import celery_app


@celery_app.task(name="jobboot.run_discovery")
def run_discovery_task(user_id: int, run_id: int | None = None, max_queries: int = 3, sources_override: dict | None = None) -> dict:
    """Exécute une veille d'offres en arrière-plan pour un utilisateur."""
    from app.database import SessionLocal
    from app.models import CandidateProfile, ScrapeRun, User
    from app.services.scraper_service import run_discovery_for_user

    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if not user:
            return {"status": "user_not_found", "user_id": user_id}

        profile = db.scalar(select(CandidateProfile).where(CandidateProfile.user_id == user.id))
        if not profile:
            profile = CandidateProfile(user_id=user.id)
            db.add(profile)
            db.commit()
            db.refresh(profile)

        existing_run = db.get(ScrapeRun, run_id) if run_id else None
        run = run_discovery_for_user(
            db,
            user,
            profile,
            max_queries=max_queries,
            sources_override=sources_override,
            existing_run=existing_run,
        )
        return {
            "status": run.status,
            "run_id": run.id,
            "total_raw": run.total_raw,
            "total_saved": run.total_saved,
        }
    finally:
        db.close()


@celery_app.task(name="jobboot.send_email_apply")
def send_email_apply_task(application_id: int) -> dict:
    return {"status": "queued", "application_id": application_id}


@celery_app.task(name="jobboot.check_freshness_all")
def check_freshness_all_task(limit_per_user: int = 30) -> dict:
    """Job nocturne (beat) : ferme les offres expirees pour tous les utilisateurs.

    Conservateur (cf. freshness_service) : seuls les signaux forts (404/410 ou
    marqueur explicite) ferment une offre ; 403/429/reseau = inconnu.
    """
    from app.database import SessionLocal
    from app.models import User
    from app.services.freshness_service import check_jobs_freshness

    totals = {"users": 0, "checked": 0, "active": 0, "expired": 0, "unknown": 0}
    db = SessionLocal()
    try:
        user_ids = db.scalars(select(User.id)).all()
    finally:
        db.close()
    for user_id in user_ids:
        db = SessionLocal()
        try:
            user = db.get(User, user_id)
            if not user:
                continue
            result = check_jobs_freshness(db, user, limit=limit_per_user)
        except Exception:
            db.rollback()
            continue
        finally:
            db.close()
        totals["users"] += 1
        for key in ("checked", "active", "expired", "unknown"):
            totals[key] += int(result.get(key, 0))
    return totals


@celery_app.task(name="jobboot.scheduled_discovery_all")
def scheduled_discovery_all_task(max_queries: int = 3) -> dict:
    """Veille quotidienne automatique + digest email des nouvelles offres.

    Pour chaque utilisateur avec profil + CV et digest active : respecte le
    quota scrape du plan (skip si epuise), lance une decouverte, puis envoie
    un digest des offres sauvegardees lors de ce run (dry-run si pas de SMTP).
    """
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import select as sa_select

    from app.database import SessionLocal
    from app.models import CandidateProfile, JobOfferRecord, User
    from app.security import check_and_consume_quota, record_audit
    from app.services.email_apply import send_new_jobs_digest
    from app.services.scraper_service import run_discovery_for_user
    from fastapi import HTTPException as FastAPIHTTPException

    totals = {"users": 0, "skipped": 0, "runs": 0, "new_jobs": 0, "digests_sent": 0}
    db = SessionLocal()
    try:
        user_ids = db.scalars(sa_select(User.id)).all()
    finally:
        db.close()

    for user_id in user_ids:
        db = SessionLocal()
        try:
            user = db.get(User, user_id)
            if not user:
                continue
            profile = db.scalar(sa_select(CandidateProfile).where(CandidateProfile.user_id == user.id))
            if not profile or not getattr(profile, "daily_digest_enabled", True):
                totals["skipped"] += 1
                continue
            if not profile.cv_path and not profile.cv_text:
                totals["skipped"] += 1
                continue
            try:
                check_and_consume_quota(db, user, "scrape")
            except FastAPIHTTPException:
                totals["skipped"] += 1
                continue
            run_started_at = datetime.now(timezone.utc)
            run = run_discovery_for_user(db, user, profile, max_queries=max_queries)
            totals["runs"] += 1
            totals["users"] += 1
            record_audit(db, user.id, "scrape_started", "celery-beat")
            if run.status != "completed" or not run.total_saved:
                continue
            new_jobs = db.scalars(
                sa_select(JobOfferRecord)
                .where(
                    JobOfferRecord.user_id == user.id,
                    JobOfferRecord.created_at >= run_started_at - timedelta(minutes=5),
                    JobOfferRecord.is_closed.is_(False),
                )
                .order_by(JobOfferRecord.score.desc())
                .limit(10)
            ).all()
            if new_jobs:
                totals["new_jobs"] += run.total_saved
                try:
                    send_new_jobs_digest(user, list(new_jobs))
                    totals["digests_sent"] += 1
                    record_audit(db, user.id, "digest_sent", "celery-beat")
                except Exception:
                    pass
                try:
                    from app.services.alert_service import send_instant_job_alerts

                    send_instant_job_alerts(user, profile, list(new_jobs))
                except Exception:
                    pass
        except Exception:
            try:
                db.rollback()
            except Exception:
                pass
            totals["skipped"] += 1
        finally:
            db.close()
    return totals
