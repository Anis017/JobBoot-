"""
Scraper pour l'APEC (Playwright).
URL : https://www.apec.fr/candidat/recherche-emploi.html/offres?motsCles={query}
"""

from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import polite_delay, retry, truncate


class ApecScraper(BaseScraper):
    """Scrape les offres d'emploi depuis l'APEC via Playwright."""

    SOURCE_NAME = "Apec"
    BASE_URL = "https://www.apec.fr/candidat/recherche-emploi.html/offres"

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        from browser import dismiss_cookies, new_page

        page = new_page()
        url = f"{self.BASE_URL}?motsCles={quote_plus(self.query)}"
        if "alternance" in self.contract_filter.lower():
            url = f"{self.BASE_URL}?motsCles={quote_plus(self.query + ' alternance')}"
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
