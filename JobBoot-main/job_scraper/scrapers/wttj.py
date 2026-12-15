"""
Scraper pour Welcome to the Jungle (Playwright).
URL : https://www.welcometothejungle.com/fr/jobs?query={query}&page=1
"""

import json
from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import normalize, polite_delay, retry, truncate


class WTTJScraper(BaseScraper):
    """Scrape les offres WTTJ via le site web (Playwright)."""

    SOURCE_NAME = "WTTJ"
    BASE_URL = "https://www.welcometothejungle.com/fr/jobs"

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        """Navigue sur WTTJ et extrait les offres depuis le HTML rendu."""
        from browser import dismiss_cookies, new_page

        page = new_page()
        url = (
            f"{self.BASE_URL}?query={quote_plus(self.query)}"
            f"&page=1&aroundQuery={quote_plus(self.location)}"
        )
        if "alternance" in self.contract_filter.lower():
            url += "&refinementList%5Bcontract_type%5D%5B%5D=apprenticeship"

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
        results: list[dict[str, Any]] = []

        for script_tag in soup.select("script[type='application/json'], script#__NEXT_DATA__"):
            try:
                data = json.loads(script_tag.string or "")
                jobs = self._extract_from_json(data)
                if jobs:
                    results.extend(jobs)
                    return results
            except (json.JSONDecodeError, TypeError):
                pass

        cards = soup.select(
            "[data-testid='search-results-list-item-wrapper'], "
            "div[class*='ais-Hits-item'], li[class*='ais-Hits-item'], "
            "article[class*='offer'], div[role='listitem']"
        )
        self.log_zero_diagnostics(url, html, len(cards))

        for card in cards:
            title_el = card.select_one(
                "h3, h4, [data-testid='job-title'], a[href*='/jobs/'] span"
            )
            company_el = card.select_one(
                "span[class*='company'], p[class*='company'], "
                "[data-testid='company-name']"
            )
            location_el = card.select_one(
                "span[class*='location'], [data-testid='job-location'], "
                "p[class*='location']"
            )
            contract_el = card.select_one(
                "span[class*='contract'], [data-testid='contract-type']"
            )
            link_el = card.select_one("a[href*='/jobs/']")

            href = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                if href.startswith("/"):
                    href = f"https://www.welcometothejungle.com{href}"

            results.append({
                "titre": title_el.get_text(strip=True) if title_el else "",
                "entreprise": company_el.get_text(strip=True) if company_el else "",
                "localisation": location_el.get_text(strip=True) if location_el else "",
                "contrat": contract_el.get_text(strip=True) if contract_el else "",
                "url": href,
                "salaire": "",
                "description": "",
                "date": "",
            })

        return results

    def _extract_from_json(self, data: Any, depth: int = 0) -> list[dict[str, Any]]:
        """Parcourt récursivement un objet JSON pour trouver des offres."""
        if depth > 8:
            return []
        results: list[dict[str, Any]] = []

        if isinstance(data, dict):
            if ("name" in data or "title" in data) and ("slug" in data or "reference" in data):
                name = data.get("name") or data.get("title", "")
                company_obj = data.get("company") or data.get("organization", {})
                company = company_obj.get("name", "") if isinstance(company_obj, dict) else str(company_obj)
                company_slug = company_obj.get("slug", "") if isinstance(company_obj, dict) else ""
                if not company_slug and company:
                    company_slug = "-".join(normalize(company).split())
                office = data.get("office", {})
                city = office.get("city", "") if isinstance(office, dict) else ""
                contract = data.get("contract_type", "")
                if isinstance(contract, dict):
                    contract = contract.get("fr", contract.get("en", ""))
                slug = data.get("slug") or data.get("reference", "")
                raw_url = data.get("url", "")
                url = (
                    raw_url
                    if raw_url
                    else (
                        f"https://www.welcometothejungle.com/fr/companies/{company_slug}/jobs/{slug}"
                        if slug and company_slug
                        else ""
                    )
                )
                desc = data.get("description", "") or data.get("body", "")
                results.append({
                    "titre": str(name),
                    "entreprise": str(company),
                    "localisation": str(city or self.location),
                    "contrat": str(contract),
                    "url": url,
                    "salaire": "",
                    "description": str(desc)[:500],
                    "date": data.get("published_at", ""),
                })
            else:
                for v in data.values():
                    results.extend(self._extract_from_json(v, depth + 1))
        elif isinstance(data, list):
            for item in data:
                results.extend(self._extract_from_json(item, depth + 1))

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
