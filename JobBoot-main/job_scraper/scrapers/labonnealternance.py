"""
Scraper pour La Bonne Alternance (plateforme officielle gouvernementale).
Interroge d'abord l'API JSON publique (plus rapide et fiable), puis bascule sur
Playwright (`domcontentloaded`) si l'API ne retourne pas de résultats.
"""

from typing import Any
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from scrapers.base import BaseScraper, JobOffer
from utils import REQUEST_TIMEOUT, default_headers, polite_delay, retry, truncate


class LaBonneAlternanceScraper(BaseScraper):
    """Scrape les offres d'apprentissage/alternance depuis La Bonne Alternance."""

    SOURCE_NAME = "LaBonneAlternance"
    BASE_URL = "https://labonnealternance.apprentissage.beta.gouv.fr/recherche-apprentissage"
    API_URL = "https://labonnealternance.apprentissage.beta.gouv.fr/api/v1/jobs"

    def _search_api(self) -> list[dict[str, Any]]:
        """Tente la récupération via l'API publique La Bonne Alternance."""
        # Coordonnées par défaut (Paris / Île-de-France) si "France" générique
        lat, lon = 48.8566, 2.3522
        if "lyon" in self.location.lower():
            lat, lon = 45.7640, 4.8357
        elif "marseille" in self.location.lower():
            lat, lon = 43.2965, 5.3698
        elif "toulouse" in self.location.lower():
            lat, lon = 43.6047, 1.4442
        elif "lille" in self.location.lower():
            lat, lon = 50.6292, 3.0573

        params = {
            "romes": "M1805,M1806,M1802,M1803,M1810",
            "latitude": lat,
            "longitude": lon,
            "radius": 60,
            "caller": "jobboot",
        }
        try:
            resp = requests.get(
                self.API_URL,
                params=params,
                headers=default_headers(),
                timeout=REQUEST_TIMEOUT,
            )
            if resp.status_code != 200:
                self.logger.debug("LaBonneAlternance API HTTP %d", resp.status_code)
                return []
            payload = resp.json()
        except Exception as exc:
            self.logger.debug("LaBonneAlternance API indisponible (%s), fallback Playwright", exc)
            return []

        results: list[dict[str, Any]] = []
        buckets = []
        for key in ("matchas", "peJobs", "partnerJobs"):
            node = payload.get(key)
            if isinstance(node, dict) and isinstance(node.get("results"), list):
                buckets.extend(node["results"])

        query_words = [w.lower() for w in self.query.split() if len(w) >= 3]
        for entry in buckets:
            title = str(entry.get("title") or "")
            if not title:
                continue
            company_obj = entry.get("company") or {}
            company = str(company_obj.get("name") or "")
            place_obj = entry.get("place") or {}
            city = str(place_obj.get("city") or place_obj.get("fullAddress") or self.location)
            contact = entry.get("contact") or {}
            email = str(contact.get("email") or "")
            job_obj = entry.get("job") or {}
            desc = str(job_obj.get("description") or entry.get("description") or "")
            url = str(entry.get("url") or "")
            if not url and entry.get("id"):
                url = f"https://labonnealternance.apprentissage.beta.gouv.fr/recherche-apprentissage?display=list&page=fiche&type=matcha&itemId={entry['id']}"

            combined = f"{title} {desc}".lower()
            if query_words and not any(w in combined for w in query_words):
                continue

            results.append({
                "titre": title,
                "entreprise": company,
                "localisation": city,
                "salaire": "",
                "url": url,
                "description": desc,
                "date": str(job_obj.get("creationDate") or ""),
                "type_contrat": str(job_obj.get("contractType") or "Alternance"),
                "recruiter_email": email,
            })
        return results

    @retry(max_attempts=2)
    def search(self) -> list[dict[str, Any]]:
        api_results = self._search_api()
        if api_results:
            return api_results

        from browser import dismiss_cookies, new_page

        page = new_page()
        url = (
            f"{self.BASE_URL}?job={quote_plus(self.query)}"
            f"&address={quote_plus(self.location)}&radius=30&diploma=&type=all"
        )
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=25_000)
            dismiss_cookies(page)
            try:
                page.wait_for_selector(
                    "div[class*='job-card'], article[class*='result'], [data-testid*='job']",
                    timeout=5_000,
                )
            except Exception:
                page.wait_for_timeout(2500)
            html = page.content()
        finally:
            page.context.close()
            polite_delay(0.5, 1.2)

        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select(
            "div[class*='job-card'], article[class*='result'], "
            "li[class*='result-item'], div[class*='c-card'], [data-testid*='job']"
        )
        self.log_zero_diagnostics(url, html, len(cards))

        results: list[dict[str, Any]] = []
        for card in cards:
            title_el = card.select_one(
                "h3, h2, [class*='job-title'], [class*='title']"
            )
            company_el = card.select_one(
                "[class*='company'], [class*='enterprise'], [class*='employer']"
            )
            location_el = card.select_one(
                "[class*='location'], [class*='address'], [class*='city']"
            )
            contract_el = card.select_one(
                "[class*='contract'], [class*='diploma'], [class*='type']"
            )
            link_el = card.select_one("a[href]")
            snippet_el = card.select_one(
                "p, [class*='description'], [class*='snippet']"
            )

            href = ""
            if link_el and link_el.get("href"):
                href = link_el["href"]
                if href.startswith("/"):
                    href = f"https://labonnealternance.apprentissage.beta.gouv.fr{href}"

            titre = title_el.get_text(strip=True) if title_el else ""
            if not titre:
                continue

            results.append({
                "titre": titre,
                "entreprise": company_el.get_text(strip=True) if company_el else "",
                "localisation": location_el.get_text(strip=True) if location_el else self.location,
                "salaire": "",
                "url": href,
                "description": snippet_el.get_text(strip=True) if snippet_el else "",
                "date": "",
                "type_contrat": contract_el.get_text(strip=True) if contract_el else "Alternance",
                "recruiter_email": "",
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
                type_contrat=item.get("type_contrat", "Alternance"),
                source=self.SOURCE_NAME,
                recruiter_email=item.get("recruiter_email", ""),
            ))
        return offers
