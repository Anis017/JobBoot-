"""
Indeed France scraper using requests (no browser) - much faster.
Uses public search endpoint with proper headers.
Falls back to browser if needed.
"""

import logging
import time
from typing import Any
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import polite_delay, retry, truncate

logger = logging.getLogger("job_scraper.scrapers.indeed_api")


class IndeedAPIScraper(BaseScraper):
    """Scrape Indeed using fast HTTP requests instead of browser."""

    SOURCE_NAME = "Indeed"
    BASE_URL = "https://fr.indeed.com/jobs"
    SEARCH_URL = "https://fr.indeed.com/jobs"

    # Headers to mimic real browser
    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "Cache-Control": "max-age=0",
    }

    def __init__(self, *args, use_api: bool = True, **kwargs):
        super().__init__(*args, **kwargs)
        self.use_api = use_api
        self.session = requests.Session()
        self.session.headers.update(self.HEADERS)

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        """Fast HTTP request to Indeed search."""
        if not self.use_api:
            return self._search_browser()

        days = max(1, min(14, round(self.published_hours / 24)))
        kw = self.query
        if "alternance" in self.contract_filter.lower() and "alternance" not in kw.lower():
            kw = f"{kw} alternance"

        params = {
            "q": kw,
            "l": self.location,
            "fromage": days,
            "limit": 50,
        }

        try:
            resp = self.session.get(self.SEARCH_URL, params=params, timeout=15)
            resp.raise_for_status()
            html = resp.text
        except Exception as exc:
            logger.warning("Indeed API request failed: %s, falling back to browser", exc)
            return self._search_browser()

        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select(
            "div.job_seen_beacon, div.resultContent, div.cardOutline, "
            "div.result, td.resultContent, div[data-jk]"
        )
        self.log_zero_diagnostics(self.SEARCH_URL, html, len(cards))

        if not cards:
            logger.warning("Indeed API returned 0 cards, may be blocked")
            return self._search_browser()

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

        polite_delay(0.3, 0.8)
        return results

    def _search_browser(self) -> list[dict[str, Any]]:
        """Fallback to browser-based scraping."""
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