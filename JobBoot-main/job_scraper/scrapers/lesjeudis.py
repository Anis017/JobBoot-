"""
Scraper pour LesJeudis.com (job board tech, filtre alternance disponible).
URL : https://www.lesjeudis.com/offres-emploi?keywords={query}&location={location}&contract=alternance
"""

from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import polite_delay, retry, truncate


class LesJeudisScraper(BaseScraper):
    """Scrape les offres d'emploi/alternance depuis LesJeudis.com."""

    SOURCE_NAME = "LesJeudis"
    BASE_URL = "https://www.lesjeudis.com/offres-emploi"

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        from browser import dismiss_cookies, new_page

        page = new_page()
        contract_qs = "&contract=alternance" if "alternance" in self.contract_filter.lower() or not self.contract_filter else ""
        url = (
            f"{self.BASE_URL}?keywords={quote_plus(self.query)}"
            f"&location={quote_plus(self.location)}{contract_qs}"
        )
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            dismiss_cookies(page)
            page.wait_for_timeout(2000)
            html = page.content()
        finally:
            page.context.close()
            polite_delay(0.5, 1.2)

        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select(
            "div[class*='job-card'], article[class*='result'], "
            "div[class*='offer-item'], li[class*='job-result'], "
            "article[class*='job'], div[class*='JobCard']"
        )
        self.log_zero_diagnostics(url, html, len(cards))

        results: list[dict[str, Any]] = []
        for card in cards:
            title_el = card.select_one(
                "h2, h3, [class*='job-title'], [class*='title']"
            )
            company_el = card.select_one(
                "[class*='company'], [class*='employer-name']"
            )
            location_el = card.select_one(
                "[class*='location'], [class*='city']"
            )
            salary_el = card.select_one(
                "[class*='salary'], [class*='remuneration']"
            )
            link_el = card.select_one("a[href]")
            snippet_el = card.select_one(
                "p, [class*='description'], [class*='snippet']"
            )

            href = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                if href.startswith("/"):
                    href = f"https://www.lesjeudis.com{href}"

            titre = title_el.get_text(strip=True) if title_el else ""
            if not titre:
                continue

            results.append({
                "titre": titre,
                "entreprise": company_el.get_text(strip=True) if company_el else "",
                "localisation": location_el.get_text(strip=True) if location_el else self.location,
                "salaire": salary_el.get_text(strip=True) if salary_el else "",
                "url": href,
                "description": snippet_el.get_text(strip=True) if snippet_el else "",
                "date": "",
                "contrat": "Alternance" if "alternance" in contract_qs else "",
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
