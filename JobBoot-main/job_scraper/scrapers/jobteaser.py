"""
Scraper pour JobTeaser (Playwright).
URL : https://www.jobteaser.com/fr/job-offers?q={query}&country=fr&published_since={days}d
"""

from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import polite_delay, retry, truncate


class JobTeaserScraper(BaseScraper):
    """Scrape les offres depuis JobTeaser."""

    SOURCE_NAME = "JobTeaser"
    BASE_URL = "https://www.jobteaser.com/fr/job-offers"

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        from browser import dismiss_cookies, new_page

        page = new_page()
        days = max(1, min(14, round(self.published_hours / 24)))
        url = f"{self.BASE_URL}?q={quote_plus(self.query)}&country=fr&published_since={days}d"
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
            "div.job-offer-card, article.offer-card, "
            "li.job-offer, div[data-testid='job-offer-card'], "
            "div[class*='offer'], li[class*='offer']"
        )
        self.log_zero_diagnostics(url, html, len(cards))

        results: list[dict[str, Any]] = []
        for card in cards:
            title_el = card.select_one(
                "h3, h2, a.job-title, span.title, "
                "a[class*='title'], span[class*='title']"
            )
            company_el = card.select_one(
                "span.company, p.company-name, "
                "div.company, span[class*='company']"
            )
            location_el = card.select_one(
                "span.location, p.location, span[class*='location']"
            )
            contract_el = card.select_one(
                "span.contract-type, span.badge, span[class*='contract']"
            )
            link_el = card.select_one("a[href]")

            href = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                if href.startswith("/"):
                    href = f"https://www.jobteaser.com{href}"

            results.append({
                "titre": title_el.get_text(strip=True) if title_el else "",
                "entreprise": company_el.get_text(strip=True) if company_el else "",
                "localisation": location_el.get_text(strip=True) if location_el else "",
                "contrat": contract_el.get_text(strip=True) if contract_el else "",
                "url": href,
                "date": "",
                "salaire": "",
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
