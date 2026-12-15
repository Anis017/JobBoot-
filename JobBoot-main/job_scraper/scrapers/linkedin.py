"""
Scraper pour LinkedIn Jobs (Playwright sync, navigateur partagé).
URL : https://www.linkedin.com/jobs/search/?keywords={query}&location={location}&f_TPR=r{seconds}
Inclut l'encodage URL, la normalisation des liens, et un helper pour enrichir
les descriptions des offres les plus prometteuses.
"""

from typing import Any
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import (
    REQUEST_TIMEOUT,
    canonicalize_url,
    default_headers,
    polite_delay,
    retry,
    truncate,
)


class LinkedInScraper(BaseScraper):
    """Scrape les offres LinkedIn via Playwright (headless Chromium)."""

    SOURCE_NAME = "LinkedIn"
    BASE_URL = "https://www.linkedin.com/jobs/search/"

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        """Navigue sur LinkedIn et extrait les offres visibles."""
        from browser import dismiss_cookies, new_page

        page = new_page()
        seconds = max(3600, int(self.published_hours) * 3600)
        kw = self.query
        if "alternance" in self.contract_filter.lower() and "alternance" not in kw.lower():
            kw = f"{kw} alternance"

        url = (
            f"{self.BASE_URL}?keywords={quote_plus(kw)}"
            f"&location={quote_plus(self.location)}&f_TPR=r{seconds}"
        )
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            dismiss_cookies(page)

            for _ in range(3):
                page.evaluate("window.scrollBy(0, 1000)")
                page.wait_for_timeout(1000)

            html = page.content()
            cards = page.query_selector_all(
                "div.base-card, li.result-card, div.job-search-card"
            )
            self.log_zero_diagnostics(url, html, len(cards))

            results: list[dict[str, Any]] = []
            for card in cards:
                title_el = card.query_selector(
                    "h3.base-search-card__title, span.sr-only"
                )
                company_el = card.query_selector(
                    "h4.base-search-card__subtitle, a.hidden-nested-link"
                )
                location_el = card.query_selector(
                    "span.job-search-card__location"
                )
                link_el = card.query_selector("a.base-card__full-link")
                date_el = card.query_selector("time")

                titre = title_el.inner_text() if title_el else ""
                entreprise = company_el.inner_text() if company_el else ""
                lieu = location_el.inner_text() if location_el else ""
                href = link_el.get_attribute("href") if link_el else ""
                date_pub = date_el.get_attribute("datetime") if date_el else ""

                results.append({
                    "titre": titre.strip(),
                    "entreprise": entreprise.strip(),
                    "localisation": lieu.strip(),
                    "url": canonicalize_url(href or ""),
                    "date": date_pub or "",
                    "salaire": "",
                    "description": "",
                })

            return results
        finally:
            page.context.close()
            polite_delay(0.5, 1.2)

    def parse(self, raw_data: list[dict[str, Any]]) -> list[JobOffer]:
        """Convertit les résultats bruts en JobOffer."""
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


def enrich_linkedin_descriptions(offers: list[JobOffer], max_fetch: int = 10) -> None:
    """
    Enrichit la description et le type de contrat des offres LinkedIn sans description
    en parallèle (budget max ~8s) pour garder la veille ultra-rapide.
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    targets = [
        offre
        for offre in offers
        if offre.source == "LinkedIn" and offre.url and not offre.description
    ][:max_fetch]
    if not targets:
        return

    def _fetch_one(offre: JobOffer) -> None:
        try:
            resp = requests.get(
                offre.url, headers=default_headers(), timeout=min(5, REQUEST_TIMEOUT)
            )
            if resp.status_code != 200:
                return
            soup = BeautifulSoup(resp.text, "html.parser")
            desc_el = soup.select_one(
                "div.show-more-less-html__markup, div.description__text"
            )
            if desc_el:
                offre.description = truncate(desc_el.get_text(" ", strip=True), 1200)
            criteria_items = soup.select("li.description__job-criteria-item")
            for item in criteria_items:
                label = item.select_one("h3")
                val = item.select_one("span")
                if label and val and "type" in label.get_text(strip=True).lower():
                    offre.type_contrat = val.get_text(strip=True)
        except Exception:
            pass

    executor = ThreadPoolExecutor(max_workers=5)
    futures = [executor.submit(_fetch_one, o) for o in targets]
    try:
        for f in as_completed(futures, timeout=8.0):
            try:
                f.result(timeout=0.5)
            except Exception:
                pass
    except TimeoutError:
        pass
    finally:
        executor.shutdown(wait=False, cancel_futures=True)
