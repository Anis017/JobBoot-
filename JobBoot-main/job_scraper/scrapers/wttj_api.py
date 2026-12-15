"""
Welcome to the Jungle (WTTJ) scraper using GraphQL API - much faster.
Uses their public GraphQL endpoint for search.
"""

import logging
import json
from typing import Any

import requests

from scrapers.base import BaseScraper, JobOffer
from utils import polite_delay, retry, truncate

logger = logging.getLogger("job_scraper.scrapers.wttj_api")


class WTTJAPIScraper(BaseScraper):
    """Scrape WTTJ using their GraphQL API - no browser needed."""

    SOURCE_NAME = "WTTJ"
    GRAPHQL_URL = "https://www.welcometothejungle.com/fr/graphql"
    BASE_URL = "https://www.welcometothejungle.com/fr/jobs"

    # GraphQL query for job search
    SEARCH_QUERY = """
    query SearchJobs(
        $query: String
        $page: Int
        $aroundQuery: String
        $refinementList: JobSearchRefinementList
    ) {
        searchJobs(
            query: $query
            page: $page
            aroundQuery: $aroundQuery
            refinementList: $refinementList
        ) {
            hits {
                id
                name
                slug
                company {
                    name
                    slug
                }
                office {
                    city
                    country
                }
                contractType
                publishedAt
                description
                remote
            }
            nbHits
            page
            hitsPerPage
        }
    }
    """

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": "https://www.welcometothejungle.com",
        "Referer": "https://www.welcometothejungle.com/",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
        "apollographql-client-name": "wttj-front",
        "apollographql-client-version": "1.0.0",
    }

    CONTRACT_MAP = {
        "alternance": "apprenticeship",
        "apprentissage": "apprenticeship",
        "professionnalisation": "apprenticeship",
        "cdi": "permanent",
        "cdd": "fixed_term",
        "stage": "internship",
        "freelance": "freelance",
    }

    def __init__(self, *args, use_api: bool = True, **kwargs):
        super().__init__(*args, **kwargs)
        self.use_api = use_api
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        """Fast GraphQL request to WTTJ."""
        if not self.use_api:
            return self._search_browser()

        # Build refinement list for contract type
        refinement_list = {}
        if self.contract_filter:
            contract_lower = self.contract_filter.lower()
            for key, value in self.CONTRACT_MAP.items():
                if key in contract_lower:
                    refinement_list["contract_type"] = [value]
                    break

        variables = {
            "query": self.query,
            "page": 1,
            "aroundQuery": self.location,
            "refinementList": refinement_list if refinement_list else None,
        }

        payload = {
            "query": self.SEARCH_QUERY,
            "variables": variables,
        }

        try:
            resp = self.session.post(self.GRAPHQL_URL, json=payload, timeout=15)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            logger.warning("WTTJ GraphQL request failed: %s, falling back to browser", exc)
            return self._search_browser()

        if "errors" in data:
            logger.warning("WTTJ GraphQL errors: %s", data["errors"])
            return self._search_browser()

        search_data = data.get("data", {}).get("searchJobs", {})
        hits = search_data.get("hits", [])

        results: list[dict[str, Any]] = []
        for hit in hits[:50]:
            company = hit.get("company", {})
            office = hit.get("office", {})
            contract = hit.get("contractType", "")

            # Map contract type back to French
            contract_fr = ""
            for fr, en in self.CONTRACT_MAP.items():
                if en == contract:
                    contract_fr = fr.capitalize()
                    break
            if not contract_fr:
                contract_fr = contract

            company_name = company.get("name", "")
            company_slug = company.get("slug", "")
            job_slug = hit.get("slug", "")

            # Build URL
            url = ""
            if job_slug and company_slug:
                url = f"https://www.welcometothejungle.com/fr/companies/{company_slug}/jobs/{job_slug}"
            elif hit.get("id"):
                url = f"https://www.welcometothejungle.com/fr/jobs/{hit['id']}"

            results.append({
                "titre": hit.get("name", ""),
                "entreprise": company_name,
                "localisation": office.get("city", "") or self.location,
                "contrat": contract_fr,
                "url": url,
                "salaire": "",
                "description": hit.get("description", "")[:500] if hit.get("description") else "",
                "date": hit.get("publishedAt", ""),
            })

        polite_delay(0.2, 0.5)

        if not results:
            logger.warning("WTTJ GraphQL returned 0 results, falling back to browser")
            return self._search_browser()

        return results

    def _search_browser(self) -> list[dict[str, Any]]:
        """Fallback to browser-based scraping."""
        from browser import dismiss_cookies, new_page
        from urllib.parse import quote_plus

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

        from bs4 import BeautifulSoup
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
                    from utils import normalize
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