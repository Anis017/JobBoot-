"""
Déduplication des offres d'emploi.
Clé unique basée sur l'URL canonique ou (entreprise + titre normalisé + ville principale).
En cas de doublon, on conserve la version avec le score le plus élevé (et la description la plus riche).
"""

import hashlib
import logging

from scrapers.base import JobOffer
from utils import canonicalize_url, normalize, normalize_title_for_dedup

logger = logging.getLogger("job_scraper.dedup")


def _offer_hash(offre: JobOffer) -> str:
    """Génère un hash MD5 stable sur (entreprise, titre normalisé, ville)."""
    company = normalize(offre.entreprise)
    title = normalize_title_for_dedup(offre.titre)
    city = normalize(offre.localisation).split(",")[0].strip() if offre.localisation else ""
    if company and title:
        key = f"{company}|{title}|{city}"
    elif offre.url:
        key = canonicalize_url(offre.url)
    else:
        key = f"{company}|{title}"
    return hashlib.md5(key.encode("utf-8")).hexdigest()


def deduplicate(offers: list[JobOffer]) -> list[JobOffer]:
    """
    Déduplique les offres : si deux offres partagent le même hash (ou URL canonique),
    on conserve celle qui a le score le plus élevé (ou la description la plus complète).
    """
    seen: dict[str, JobOffer] = {}
    url_to_key: dict[str, str] = {}

    for offre in offers:
        offre.url = canonicalize_url(offre.url) or offre.url
        h = _offer_hash(offre)
        if offre.url and offre.url in url_to_key:
            h = url_to_key[offre.url]
        elif offre.url:
            url_to_key[offre.url] = h

        existing = seen.get(h)
        if existing is None:
            seen[h] = offre
        else:
            better_score = offre.score > existing.score
            same_score_richer = (
                offre.score == existing.score
                and len(offre.description or "") > len(existing.description or "")
            )
            if better_score or same_score_richer:
                seen[h] = offre

    deduped = list(seen.values())
    removed = len(offers) - len(deduped)
    if removed:
        logger.info("%d doublon(s) supprimé(s).", removed)
    else:
        logger.info("Aucun doublon détecté.")

    return deduped
