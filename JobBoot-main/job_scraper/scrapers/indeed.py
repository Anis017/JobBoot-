"""
Scraper pour Indeed France (Playwright).
URL : https://fr.indeed.com/jobs?q={query}&l={location}&fromage={days}
"""

from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import polite_delay, retry, truncate


class IndeedScraper(BaseScraper):
    """Scrape les offres d'emploi depuis Indeed France via Playwright."""

    SOURCE_NAME = "Indeed"
    BASE_URL = "https://fr.indeed.com/jobs"

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        """Charge la page Indeed avec Playwright puis parse le HTML."""
        from browser import dismiss_cookies, new_page

        page = new_page()
        days = max(1, min(14, round(self.published_hours / 24)))
        kw = self.query
        if "alternance" in self.contract_filter.lower() and "alternance" not in kw.lower():
            kw = f"{kw} alternance"

        url = (
            f"{self.BASE_URL}?q={quote_plus(kw)}"
            f"&l={quote_plus(self.location)}&fromage={days}&limit=50"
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
            "div.job_seen_beacon, div.resultContent, div.cardOutline, "
            "div.result, td.resultContent, div[data-jk]"
        )
        self.log_zero_diagnostics(url, html, len(cards))

        results: list[dict[str, Any]] = []
        for card in cards:
            title_el = card.select_one(
                "h2.jobTitle a, h2.jobTitle span, a[data-jk] span"
            )
            company_el = card.select_one(
                "[data-testid='company-name'], span.companyName, "
                "span[data-testid='company-name']"
            )
            location_el = card.select_one(
                "[data-testid='text-location'], div.companyLocation, "
                "span[data-testid='text-location']"
            )
            salary_el = card.select_one(
                "div.salary-snippet-container, "
                "div.metadata.salary-snippet-container, "
                "[data-testid='attribute_snippet_testid']"
            )
            link_el = card.select_one("a[href*='/rc/'], a[data-jk], h2 a")
            snippet_el = card.select_one(
                "div.job-snippet, table.jobCardShelfContainer, "
                "div[class*='snippet']"
            )

            href = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                if href.startswith("/"):
                    href = f"https://fr.indeed.com{href}"

            results.append({
                "titre": title_el.get_text(strip=True) if title_el else "",
                "entreprise": company_el.get_text(strip=True) if company_el else "",
                "localisation": location_el.get_text(strip=True) if location_el else "",
                "salaire": salary_el.get_text(strip=True) if salary_el else "",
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
                source=self.SOURCE_NAME,
            ))
        return offers
