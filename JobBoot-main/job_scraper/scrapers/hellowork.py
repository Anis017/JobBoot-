"""
Scraper pour HelloWork (Playwright).
URL : https://www.hellowork.com/fr-fr/emploi/recherche.html?k={query}&l={location}&d={days}
"""

from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import polite_delay, retry, truncate


class HelloWorkScraper(BaseScraper):
    """Scrape les offres d'emploi depuis HelloWork via Playwright."""

    SOURCE_NAME = "HelloWork"
    BASE_URL = "https://www.hellowork.com/fr-fr/emploi/recherche.html"

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        from browser import dismiss_cookies, new_page

        page = new_page()
        days = max(1, min(7, round(self.published_hours / 24)))
        contract_qs = "&c=Alternance" if "alternance" in self.contract_filter.lower() else ""
        url = (
            f"{self.BASE_URL}?k={quote_plus(self.query)}"
            f"&l={quote_plus(self.location)}&d={days}{contract_qs}"
        )
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            dismiss_cookies(page)
            page.wait_for_timeout(2000)

            for _ in range(2):
                page.evaluate("window.scrollBy(0, document.body.scrollHeight)")
                page.wait_for_timeout(800)

            html = page.content()
        finally:
            page.context.close()
            polite_delay(0.5, 1.2)

        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select(
            "li[data-cy='offerCard'], div.offer-card, article.tw-card, "
            "div[class*='jobCard'], a[class*='offer'], li[class*='offer']"
        )
        self.log_zero_diagnostics(url, html, len(cards))

        results: list[dict[str, Any]] = []
        for card in cards:
            title_el = card.select_one(
                "h3, h2, [data-cy='offerTitle'], a.offer-title, "
                "span[class*='title']"
            )
            company_el = card.select_one(
                "[data-cy='companyName'], span.company-name, "
                "p.company, span[class*='company']"
            )
            location_el = card.select_one(
                "[data-cy='location'], span.location, "
                "p.location, span[class*='location']"
            )
            salary_el = card.select_one(
                "[data-cy='salary'], span.salary, span[class*='salary']"
            )
            contract_el = card.select_one(
                "[data-cy='contractType'], span[class*='contract'], "
                "span.badge"
            )
            link_el = card.select_one("a[href]")
            date_el = card.select_one("time, span.date")

            href = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                if href.startswith("/"):
                    href = f"https://www.hellowork.com{href}"

            results.append({
                "titre": title_el.get_text(strip=True) if title_el else "",
                "entreprise": company_el.get_text(strip=True) if company_el else "",
                "localisation": location_el.get_text(strip=True) if location_el else "",
                "salaire": salary_el.get_text(strip=True) if salary_el else "",
                "contrat": contract_el.get_text(strip=True) if contract_el else "",
                "url": href,
                "date": date_el.get_text(strip=True) if date_el else "",
                "description": "",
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
