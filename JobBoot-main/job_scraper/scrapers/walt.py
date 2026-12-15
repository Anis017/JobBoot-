"""
Scraper pour Walt Community (plateforme dédiée à l'alternance, gros volume IT/business).
URL : https://walt.community/offres?search={query}&location={location}
"""

from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import polite_delay, retry, truncate


class WaltScraper(BaseScraper):
    """Scrape les offres d'alternance depuis Walt Community."""

    SOURCE_NAME = "Walt"
    BASE_URL = "https://walt.community/offres"

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        from browser import dismiss_cookies, new_page

        page = new_page()
        url = f"{self.BASE_URL}?search={quote_plus(self.query)}&location={quote_plus(self.location)}"
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=25_000)
            dismiss_cookies(page)
            try:
                page.wait_for_selector(
                    "div[class*='job'], article[class*='offer'], a[href*='/offres/']",
                    timeout=5_000,
                )
            except Exception:
                page.wait_for_timeout(2000)

            html = page.content()
        finally:
            page.context.close()
            polite_delay(0.5, 1.2)

        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select(
            "div[class*='job-card'], article[class*='offer'], "
            "div[class*='listing-item'], li[class*='job-item'], "
            "a[href*='/offres/'][class*='card']"
        )
        self.log_zero_diagnostics(url, html, len(cards))

        results: list[dict[str, Any]] = []
        for card in cards:
            title_el = card.select_one(
                "h2, h3, [class*='job-title'], [class*='title']"
            )
            company_el = card.select_one(
                "[class*='company'], [class*='employer']"
            )
            location_el = card.select_one(
                "[class*='location'], [class*='city']"
            )
            link_el = card if card.name == "a" else card.select_one("a[href]")
            snippet_el = card.select_one(
                "p, [class*='description'], [class*='summary']"
            )

            href = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                if href.startswith("/"):
                    href = f"https://walt.community{href}"

            titre = title_el.get_text(strip=True) if title_el else ""
            if not titre:
                continue

            results.append({
                "titre": titre,
                "entreprise": company_el.get_text(strip=True) if company_el else "",
                "localisation": location_el.get_text(strip=True) if location_el else self.location,
                "salaire": "",
                "url": href,
                "description": snippet_el.get_text(strip=True) if snippet_el else "",
                "date": "",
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
                type_contrat="Alternance",
                source=self.SOURCE_NAME,
            ))
        return offers
