"""
Freshness check des offres sauvegardées : re-vérifie l'URL de chaque offre
et marque celles qui ont expiré (404/410 ou marquage explicite dans la page).

Conservateur par design : un blocage anti-bot (403/429), une erreur réseau ou
une page ambiguë ne ferment jamais l'offre — seul un signal fort le fait.
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from urllib.parse import urljoin

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import JobOfferRecord, User
from app.services.url_guard import validate_public_url

logger = logging.getLogger("jobboot.freshness")

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

_EXPIRED_MARKERS = (
    "offre expirée",
    "offre expiree",
    "n'est plus disponible",
    "n’est plus disponible",
    "cette offre n'existe plus",
    "poste déjà pourvu",
    "poste deja pourvu",
    "candidatures fermées",
    "candidatures fermees",
    "no longer accepting applications",
    "this job is no longer available",
    "this position has been filled",
    "job expired",
    "posting has closed",
    "applications are closed",
)


def classify_freshness(status_code: int, body_text: str) -> str:
    """Retourne 'active' | 'expired' | 'unknown' pour une réponse HTTP de page offre."""
    if status_code in (404, 410):
        return "expired"
    if status_code != 200:
        return "unknown"
    lowered = (body_text or "").lower()
    if any(marker in lowered for marker in _EXPIRED_MARKERS):
        return "expired"
    return "active"


_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
_MAX_REDIRECTS = 5


def fetch_offer_page(url: str) -> tuple[int, str]:
    """GET la page offre. Retourne (status_code, texte tronqué). Lève en cas d'erreur réseau.

    Chaque saut (URL initiale + redirections) est validé par le garde SSRF :
    une redirection vers une IP privée/métadonnée est bloquée avant le fetch.
    """
    current = validate_public_url(url)
    with httpx.Client(
        follow_redirects=False,
        timeout=6.0,
        headers={"User-Agent": _USER_AGENT},
    ) as client:
        for _hop in range(_MAX_REDIRECTS + 1):
            resp = client.get(current)
            if resp.status_code in _REDIRECT_STATUSES:
                location = resp.headers.get("location", "")
                if not location:
                    return resp.status_code, resp.text[:30000]
                current = validate_public_url(urljoin(current, location))
                continue
            return resp.status_code, resp.text[:30000]
    raise ValueError("Too many redirects")


def check_jobs_freshness(db: Session, user: User, limit: int = 30) -> dict[str, Any]:
    """Vérifie les offres non fermées de l'utilisateur (récentes d'abord) et ferme les expirées."""
    stmt = (
        select(JobOfferRecord)
        .where(JobOfferRecord.user_id == user.id, JobOfferRecord.is_closed.is_(False))
        .order_by(JobOfferRecord.created_at.desc())
        .limit(limit)
    )
    jobs = db.scalars(stmt).all()

    def _check(job: JobOfferRecord) -> tuple[JobOfferRecord, str]:
        url = job.apply_url or job.url
        if not url:
            return job, "unknown"
        try:
            status_code, text = fetch_offer_page(url)
            return job, classify_freshness(status_code, text)
        except httpx.HTTPError as exc:
            logger.warning("Freshness check échoué pour job %s (%s): %s", job.id, url, exc)
            return job, "unknown"
        except Exception as exc:  # tout échec réseau = inconnu, jamais fermé
            logger.warning("Freshness check échoué pour job %s: %s", job.id, exc)
            return job, "unknown"

    counts = {"checked": 0, "active": 0, "expired": 0, "unknown": 0}
    expired_ids: list[int] = []
    if jobs:
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = [executor.submit(_check, job) for job in jobs]
            for fut in as_completed(futures):
                job, verdict = fut.result()
                counts["checked"] += 1
                counts[verdict] += 1
                if verdict == "expired":
                    job.is_closed = True
                    expired_ids.append(job.id)
        db.commit()

    return {**counts, "expired_ids": expired_ids}
