"""
Scraper pour Glassdoor France (Playwright).
URL : https://www.glassdoor.fr/Emploi/offres.htm?sc.keyword={query}&locT=C&fromAge={days}
"""

from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import polite_delay, retry, truncate


class GlassdoorScraper(BaseScraper):
    """Scrape les offres d'emploi depuis Glassdoor France."""

    SOURCE_NAME = "Glassdoor"
    BASE_URL = "https://www.glassdoor.fr/Emploi/offres.htm"

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        from browser import dismiss_cookies, new_page

        page = new_page()
        days = max(1, min(14, round(self.published_hours / 24)))
        kw = self.query
        if "alternance" in self.contract_filter.lower() and "alternance" not in kw.lower():
            kw = f"{kw} alternance"

        url = f"{self.BASE_URL}?sc.keyword={quote_plus(kw)}&locT=C&fromAge={days}"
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
            "li.react-job-listing, div.jobCard, "
            "article[data-test='jobListing'], li[data-test='jobListing'], "
            "li[class*='JobsList_job'], div[class*='JobCard']"
        )
        self.log_zero_diagnostics(url, html, len(cards))

        results: list[dict[str, Any]] = []
        for card in cards:
            title_el = card.select_one(
                "a.jobTitle, [data-test='job-title'], h2 a, "
                "a[class*='jobTitle']"
            )
            company_el = card.select_one(
                "div.employer-name, [data-test='emp-name'], "
                "span.EmployerProfile, span[class*='employer']"
            )
            location_el = card.select_one(
                "span.loc, [data-test='emp-location'], "
                "span.location, span[class*='location']"
            )
            salary_el = card.select_one(
                "span.salary, [data-test='detailSalary'], "
                "span[class*='salary']"
            )
            link_el = card.select_one("a[href*='/emploi/'], a[href*='job-listing']")
            if not link_el:
                link_el = card.select_one("a[href]")

            href = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                if href.startswith("/"):
                    href = f"https://www.glassdoor.fr{href}"

            results.append({
                "titre": title_el.get_text(strip=True) if title_el else "",
                "entreprise": company_el.get_text(strip=True) if company_el else "",
                "localisation": location_el.get_text(strip=True) if location_el else "",
                "salaire": salary_el.get_text(strip=True) if salary_el else "",
                "url": href,
                "date": "",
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
                source=self.SOURCE_NAME,
            ))
        return offers
