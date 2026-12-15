"""
APEC scraper using RSS feed (request-based) - much faster and reliable.
RSS endpoint: https://www.apec.fr/candidat/recherche-emploi.html/flux/rss
"""

import logging
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote_plus

import requests
import feedparser
from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import polite_delay, retry, truncate

logger = logging.getLogger("job_scraper.scrapers.apec_api")


class ApecAPIScraper(BaseScraper):
    """Scrape APEC using their RSS feed - no browser needed."""

    SOURCE_NAME = "Apec"
    RSS_URL = "https://www.apec.fr/candidat/recherche-emploi.html/flux/rss"
    SEARCH_URL = "https://www.apec.fr/candidat/recherche-emploi.html/offres"

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/rss+xml, application/xml, text/xml, */*",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
    }

    def __init__(self, *args, use_api: bool = True, **kwargs):
        super().__init__(*args, **kwargs)
        self.use_api = use_api
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        """Fast RSS feed request."""
        if not self.use_api:
            return self._search_browser()

        # Build RSS query parameters
        params = {
            "motsCles": self.query,
        }
        if "alternance" in self.contract_filter.lower():
            params["motsCles"] = f"{self.query} alternance"
        elif self.contract_filter:
            params["typeContrat"] = self.contract_filter

        try:
            resp = self.session.get(self.RSS_URL, params=params, timeout=15)
            resp.raise_for_status()
        except Exception as exc:
            logger.warning("APEC RSS request failed: %s, falling back to browser", exc)
            return self._search_browser()

        # Parse RSS feed
        feed = feedparser.parse(resp.content)
        results: list[dict[str, Any]] = []

        for entry in feed.entries[:50]:
            # Extract job details from RSS entry
            title = entry.get("title", "")
            link = entry.get("link", "")
            summary = entry.get("summary", "")
            published = entry.get("published", "")

            # Parse summary for company, location, contract
            company = ""
            location = ""
            contrat = ""
            salary = ""

            if summary:
                soup = BeautifulSoup(summary, "html.parser")
                text = soup.get_text(" ", strip=True)

                # Extract company (usually first part before dash or pipe)
                company_match = re.search(r"^([^-|]+)", text)
                if company_match:
                    company = company_match.group(1).strip()

                # Extract location
                loc_match = re.search(r"(?:à|dans|localisation)[:\s]+([^|]+)", text, re.IGNORECASE)
                if loc_match:
                    location = loc_match.group(1).strip()

                # Extract contract type
                contrat_match = re.search(r"(CDI|CDD|Alternance|Stage|Freelance|Intérim)", text, re.IGNORECASE)
                if contrat_match:
                    contrat = contrat_match.group(1)

                # Extract salary
                salary_match = re.search(r"(\d{2,3}\s*\d{3}\s*€|\d+\s*k€)", text, re.IGNORECASE)
                if salary_match:
                    salary = salary_match.group(1)

            results.append({
                "titre": title,
                "entreprise": company,
                "localisation": location,
                "salaire": salary,
                "url": link,
                "date": published,
                "description": truncate(summary, 500) if summary else "",
                "contrat": contrat,
            })

        polite_delay(0.2, 0.5)

        if not results:
            logger.warning("APEC RSS returned 0 results, falling back to browser")
            return self._search_browser()

        return results

    def _search_browser(self) -> list[dict[str, Any]]:
        """Fallback to browser-based scraping."""
        from browser import dismiss_cookies, new_page

        page = new_page()
        url = f"{self.SEARCH_URL}?motsCles={quote_plus(self.query)}"
        if "alternance" in self.contract_filter.lower():
            url = f"{self.SEARCH_URL}?motsCles={quote_plus(self.query + ' alternance')}"
        elif self.contract_filter:
            url = f"{url}&typeContrat={quote_plus(self.contract_filter)}"

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            dismiss_cookies(page)
            page.wait_for_timeout(2500)

            for _ in range(2):
                page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
                page.wait_for_timeout(900)

            html = page.content()
        finally:
            page.context.close()
            polite_delay(0.5, 1.2)

        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select(
            ".card-offer, [class*='card-offer'], "
            "div[class*='offer-item'], article[class*='offer'], "
            "a[class*='offer-card'], a[href*='/detail-offre/']"
        )
        self.log_zero_diagnostics(url, html, len(cards))

        results: list[dict[str, Any]] = []
        for card in cards:
            title_el = card.select_one(
                "h2, h3, [class*='title'], span[class*='title']"
            )
            company_el = card.select_one(
                "[class*='company'], [class*='entreprise'], "
                "span[class*='company']"
            )
            location_el = card.select_one(
                "[class*='location'], [class*='lieu'], "
                "span[class*='localisation']"
            )
            salary_el = card.select_one(
                "[class*='salary'], [class*='salaire']"
            )
            contract_el = card.select_one(
                "[class*='contract'], [class*='contrat'], ul.details-offer li"
            )
            link_el = card if card.name == "a" else card.select_one("a[href*='offre'], a[href]")
            date_el = card.select_one("time, [class*='date']")

            href = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                if href.startswith("/"):
                    href = f"https://www.apec.fr{href}"

            results.append({
                "titre": title_el.get_text(strip=True) if title_el else "",
                "entreprise": company_el.get_text(strip=True) if company_el else "",
                "localisation": location_el.get_text(strip=True) if location_el else "",
                "salaire": salary_el.get_text(strip=True) if salary_el else "",
                "url": href,
                "date": date_el.get_text(strip=True) if date_el else "",
                "description": "",
                "contrat": contract_el.get_text(strip=True) if contract_el else "",
            })

        return results

    def parse(self, raw_data: list[dict[str, Any]]) -> list[JobOffer]:
        offers: list[JobOffer] = []
        for item in raw_data:
            if not item.get("titre"):
                continue
            offers.append(JobOffer(
                titre=item["titre"],
                entreprise=item.get("entreprise", ""),
                localisation=item.get("localisation", ""),
                salaire=item.get("salaire", ""),
                date_publication=item.get("date", ""),
                url=item.get("url", ""),
                description=truncate(item.get("description", ""), 500),
                type_contrat=item.get("contrat", ""),
                source=self.SOURCE_NAME,
            ))
        return offers