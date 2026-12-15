"""
Classe abstraite pour tous les scrapers d'offres d'emploi.
Chaque source (Indeed, LinkedIn, etc.) hérite de BaseScraper
et implémente search() et parse().
"""

import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class JobOffer:
    """Représentation normalisée d'une offre d'emploi."""
    titre: str = ""
    entreprise: str = ""
    localisation: str = ""
    salaire: str = ""
    date_publication: str = ""
    url: str = ""
    description: str = ""
    type_contrat: str = ""
    source: str = ""
    stack_detectee: list[str] = field(default_factory=list)
    score: int = 0
    apply_url: str = ""
    recruiter_email: str = ""


_ANTIBOT_MARKERS = (
    "datadome",
    "cf-browser-verification",
    "challenge-platform",
    "captcha",
    "just a moment",
    "access denied",
    "verify you are human",
    "authwall",
)


class BaseScraper(ABC):
    """Interface commune pour tous les scrapers."""

    SOURCE_NAME: str = "unknown"

    def __init__(
        self,
        query: str,
        location: str,
        contract_filter: str = "",
        published_hours: int = 168,
    ) -> None:
        self.query = query
        self.location = location
        self.contract_filter = contract_filter
        self.published_hours = published_hours
        self.logger = logging.getLogger(f"job_scraper.scrapers.{self.SOURCE_NAME}")
        self.errors: list[str] = []

    def log_zero_diagnostics(self, url: str, html: str, card_count: int) -> None:
        """Journalise un diagnostic concis lorsqu'un scraper remonte 0 carte."""
        if card_count > 0:
            return
        title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        page_title = " ".join(title_match.group(1).split())[:100] if title_match else "?"
        html_lower = html.lower()
        blocked_by = [m for m in _ANTIBOT_MARKERS if m in html_lower]
        if blocked_by:
            msg = (
                f"{self.SOURCE_NAME} — blocage anti-bot/auth détecté ({', '.join(blocked_by)}) "
                f"sur {url} [title='{page_title}']"
            )
            self.logger.warning(msg)
            self.errors.append(msg)
        else:
            self.logger.debug(
                "%s — 0 carte trouvée sur %s [html=%d octets, title='%s']",
                self.SOURCE_NAME, url, len(html), page_title,
            )

    @abstractmethod
    def search(self) -> list[dict[str, Any]]:
        """Lance la recherche et renvoie les données brutes."""
        ...

    @abstractmethod
    def parse(self, raw_data: list[dict[str, Any]]) -> list[JobOffer]:
        """Transforme les données brutes en liste de JobOffer."""
        ...

    def run(self) -> list[JobOffer]:
        """Exécute search → parse avec gestion d'erreurs."""
        try:
            self.logger.info("Démarrage du scraping %s…", self.SOURCE_NAME)
            raw = self.search()
            offers = self.parse(raw)
            self.logger.info(
                "%s — %d offre(s) récupérée(s).", self.SOURCE_NAME, len(offers)
            )
            return offers
        except Exception as exc:
            msg = f"{self.SOURCE_NAME} — erreur : {exc}"
            self.logger.error(msg, exc_info=True)
            self.errors.append(msg)
            return []
