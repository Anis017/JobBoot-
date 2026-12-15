"""
Scraper multi-sources Open-Web (APIs publiques sans CAPTCHA + feeds ATS directs Lever / Greenhouse / Ashby).
Permet d'accéder à des centaines d'entreprises et job boards mondiaux/européens en < 4 secondes.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import re
from typing import Any
from urllib.parse import quote_plus

import requests

from scrapers.base import BaseScraper, JobOffer
from utils import default_headers, truncate


def clean_text(val: str | None) -> str:
    return re.sub(r"\s+", " ", (val or "")).strip()

logger = logging.getLogger("job_scraper.scrapers.OpenWeb")

_GREENHOUSE_BOARDS = [
    ("datadog", "Datadog"),
    ("algolia", "Algolia"),
    ("mirakl", "Mirakl"),
    ("backmarket", "Back Market"),
    ("dataiku", "Dataiku"),
    ("discord", "Discord"),
    ("duolingo", "Duolingo"),
]

_LEVER_BOARDS = [
    ("alan", "Alan"),
    ("payfit", "PayFit"),
    ("spendesk", "Spendesk"),
    ("swile", "Swile"),
    ("contentsquare", "Contentsquare"),
    ("blablacar", "BlaBlaCar"),
]

_ASHBY_BOARDS = [
    ("qonto", "Qonto"),
    ("linear", "Linear"),
    ("replit", "Replit"),
]

_SMARTRECRUITERS_COMPANIES = [
    ("Thales", "Thales"),
]


class OpenWebScraper(BaseScraper):
    SOURCE_NAME = "OpenWeb"

    def parse(self, raw_data: list[JobOffer]) -> list[JobOffer]:
        return raw_data

    def _query_terms(self) -> list[str]:
        stop = {"de", "du", "des", "le", "la", "et", "en", "à", "a", "junior", "assistant", "charge", "chargé"}
        words = [w.lower() for w in re.findall(r"[a-zA-ZÀ-ÿ0-9+#]{2,}", self.query)]
        filtered = [w for w in words if w not in stop]
        return filtered or words

    def _matches_query(self, title: str, desc: str = "") -> bool:
        terms = self._query_terms()
        if not terms:
            return True
        hay = f"{title} {desc}".lower()
        hits = sum(1 for t in terms if t in hay)
        return hits >= 1

    def _fetch_arbeitnow(self) -> list[JobOffer]:
        offers: list[JobOffer] = []
        resp = requests.get("https://www.arbeitnow.com/api/job-board-api", headers=default_headers(), timeout=6)
        if resp.status_code != 200:
            return offers
        for item in (resp.json().get("data") or [])[:80]:
            title = clean_text(item.get("title", ""))
            desc = clean_text(re.sub(r"<[^>]+>", " ", item.get("description", "")))
            if not title or not self._matches_query(title, desc):
                continue
            offers.append(
                JobOffer(
                    titre=title,
                    entreprise=clean_text(item.get("company_name", "")),
                    localisation=clean_text(item.get("location", "")) or ("Remote" if item.get("remote") else "Europe"),
                    url=item.get("url", ""),
                    description=truncate(desc, 1200),
                    type_contrat=", ".join(item.get("job_types") or []) or "CDI / Alternance",
                    source="Arbeitnow",
                )
            )
        return offers

    def _fetch_remotive(self) -> list[JobOffer]:
        offers: list[JobOffer] = []
        q = quote_plus(" ".join(self._query_terms()[:2]))
        resp = requests.get(f"https://remotive.com/api/remote-jobs?search={q}&limit=25", headers=default_headers(), timeout=6)
        if resp.status_code != 200:
            return offers
        for item in (resp.json().get("jobs") or [])[:25]:
            title = clean_text(item.get("title", ""))
            if not title:
                continue
            desc = clean_text(re.sub(r"<[^>]+>", " ", item.get("description", "")))
            offers.append(
                JobOffer(
                    titre=title,
                    entreprise=clean_text(item.get("company_name", "")),
                    localisation=clean_text(item.get("candidate_required_location", "")) or "Remote",
                    salaire=clean_text(item.get("salary", "")),
                    date_publication=clean_text(item.get("publication_date", ""))[:10],
                    url=item.get("url", ""),
                    description=truncate(desc, 1200),
                    type_contrat=clean_text(item.get("job_type", "")) or "Full-time",
                    source="Remotive",
                )
            )
        return offers

    def _fetch_himalayas(self) -> list[JobOffer]:
        offers: list[JobOffer] = []
        resp = requests.get("https://himalayas.app/jobs/api?limit=30", headers=default_headers(), timeout=6)
        if resp.status_code != 200:
            return offers
        for item in (resp.json().get("jobs") or [])[:30]:
            title = clean_text(item.get("title", ""))
            desc = clean_text(re.sub(r"<[^>]+>", " ", item.get("description", "")))
            if not title or not self._matches_query(title, desc):
                continue
            offers.append(
                JobOffer(
                    titre=title,
                    entreprise=clean_text(item.get("companyName", "")),
                    localisation=", ".join(item.get("locationRestrictions") or []) or "Remote",
                    url=item.get("applicationLink", "") or item.get("guid", ""),
                    description=truncate(desc, 1200),
                    type_contrat=clean_text(item.get("employmentType", "")) or "Full-time",
                    source="Himalayas",
                )
            )
        return offers

    def _fetch_greenhouse_board(self, slug: str, company: str) -> list[JobOffer]:
        offers: list[JobOffer] = []
        resp = requests.get(
            f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
            headers=default_headers(),
            timeout=5,
        )
        if resp.status_code != 200:
            return offers
        for item in resp.json().get("jobs") or []:
            title = clean_text(item.get("title", ""))
            desc = clean_text(re.sub(r"<[^>]+>", " ", item.get("content", "")))
            if not title or not self._matches_query(title, desc):
                continue
            loc = clean_text((item.get("location") or {}).get("name", ""))
            offers.append(
                JobOffer(
                    titre=title,
                    entreprise=item.get("company_name") or company,
                    localisation=loc or "France / Remote",
                    url=item.get("absolute_url", ""),
                    apply_url=item.get("absolute_url", ""),
                    description=truncate(desc, 1200),
                    source="Greenhouse",
                )
            )
        return offers

    def _fetch_lever_board(self, slug: str, company: str) -> list[JobOffer]:
        offers: list[JobOffer] = []
        resp = requests.get(
            f"https://api.lever.co/v0/postings/{slug}?mode=json",
            headers=default_headers(),
            timeout=5,
        )
        if resp.status_code != 200:
            return offers
        for item in resp.json() or []:
            title = clean_text(item.get("text", ""))
            desc = clean_text(item.get("descriptionPlain", ""))
            if not title or not self._matches_query(title, desc):
                continue
            cats = item.get("categories") or {}
            offers.append(
                JobOffer(
                    titre=title,
                    entreprise=company,
                    localisation=clean_text(cats.get("location", "")) or "France",
                    url=item.get("hostedUrl", ""),
                    apply_url=item.get("applyUrl", "") or item.get("hostedUrl", ""),
                    description=truncate(desc, 1200),
                    type_contrat=clean_text(cats.get("commitment", "")),
                    source="Lever",
                )
            )
        return offers

    def _fetch_ashby_board(self, slug: str, company: str) -> list[JobOffer]:
        offers: list[JobOffer] = []
        resp = requests.get(
            f"https://api.ashbyhq.com/posting-api/job-board/{slug}",
            headers=default_headers(),
            timeout=5,
        )
        if resp.status_code != 200:
            return offers
        for item in resp.json().get("jobs") or []:
            title = clean_text(item.get("title", ""))
            desc = clean_text(item.get("descriptionPlain", ""))
            if not title or not self._matches_query(title, desc):
                continue
            offers.append(
                JobOffer(
                    titre=title,
                    entreprise=company,
                    localisation=clean_text(item.get("location", "")) or "France",
                    url=item.get("jobUrl", ""),
                    apply_url=item.get("applyUrl", "") or item.get("jobUrl", ""),
                    description=truncate(desc, 1200),
                    type_contrat=clean_text(item.get("employmentType", "")),
                    source="Ashby",
                )
            )
        return offers

    def _fetch_smartrecruiters_company(self, slug: str, company: str) -> list[JobOffer]:
        """API publique SmartRecruiters : GET /v1/companies/{slug}/postings (sans clé)."""
        offers: list[JobOffer] = []
        try:
            resp = requests.get(
                f"https://api.smartrecruiters.com/v1/companies/{slug}/postings",
                params={"limit": 100, "offset": 0},
                headers=default_headers(),
                timeout=6,
            )
        except requests.RequestException:
            return offers
        if resp.status_code != 200:
            return offers
        for item in (resp.json().get("content") or []):
            title = clean_text(item.get("name", ""))
            if not title or not self._matches_query(title):
                continue
            company_name = ((item.get("company") or {}).get("name") or company)
            loc = clean_text((item.get("location") or {}).get("fullLocation", ""))
            contract = clean_text((item.get("typeOfEmployment") or {}).get("label", ""))
            ref_number = item.get("refNumber") or ""
            url = f"https://jobs.smartrecruiters.com/{slug}/{ref_number}" if ref_number else ""
            offers.append(
                JobOffer(
                    titre=title,
                    entreprise=company_name,
                    localisation=loc or "France / Europe",
                    date_publication=(item.get("releasedDate") or "")[:10],
                    url=url,
                    apply_url=url,
                    type_contrat=contract,
                    source="SmartRecruiters",
                )
            )
        return offers

    def search(self) -> list[JobOffer]:
        tasks: list[Any] = [
            self._fetch_arbeitnow,
            self._fetch_remotive,
            self._fetch_himalayas,
        ]
        for slug, comp in _GREENHOUSE_BOARDS:
            tasks.append(lambda s=slug, c=comp: self._fetch_greenhouse_board(s, c))
        for slug, comp in _LEVER_BOARDS:
            tasks.append(lambda s=slug, c=comp: self._fetch_lever_board(s, c))
        for slug, comp in _ASHBY_BOARDS:
            tasks.append(lambda s=slug, c=comp: self._fetch_ashby_board(s, c))
        for slug, comp in _SMARTRECRUITERS_COMPANIES:
            tasks.append(lambda s=slug, c=comp: self._fetch_smartrecruiters_company(s, c))

        results: list[JobOffer] = []
        executor = ThreadPoolExecutor(max_workers=10)
        futures = [executor.submit(fn) for fn in tasks]
        try:
            for fut in as_completed(futures, timeout=10.0):
                try:
                    results.extend(fut.result(timeout=1.0))
                except Exception:
                    pass
        except TimeoutError:
            pass
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

        logger.info("OpenWeb — %d offre(s) agrégée(s) (Arbeitnow/Remotive/Himalayas/ATS).", len(results))
        return results
