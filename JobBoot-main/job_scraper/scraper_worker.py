"""
Worker module for parallel scraping - runs in separate processes.
Each process initializes its own browser instance.
Uses API-based scrapers for speed, with browser fallback.
Parallelizes sources within each query using ThreadPoolExecutor.
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from browser import close_browser
from config import SearchContext
from scrapers.base import BaseScraper, JobOffer
from scrapers.apec_api import ApecAPIScraper
from scrapers.cadremploi import CadremploiScraper
from scrapers.chooseyourboss import ChooseYourBossScraper
from scrapers.glassdoor import GlassdoorScraper
from scrapers.hellowork import HelloWorkScraper
from scrapers.indeed_api import IndeedAPIScraper
from scrapers.jobteaser import JobTeaserScraper
from scrapers.labonnealternance import LaBonneAlternanceScraper
from scrapers.lesjeudis import LesJeudisScraper
from scrapers.linkedin import LinkedInScraper
from scrapers.open_web import OpenWebScraper
from scrapers.walt import WaltScraper
from scrapers.web_search import WebSearchScraper
from scrapers.wttj_api import WTTJAPIScraper

logger = logging.getLogger("job_scraper.worker")

_SCRAPER_REGISTRY: list[tuple[str, type[BaseScraper]]] = [
    ("indeed", IndeedAPIScraper),
    ("linkedin", LinkedInScraper),
    ("welcome_to_the_jungle", WTTJAPIScraper),
    ("hellowork", HelloWorkScraper),
    ("apec", ApecAPIScraper),
    ("glassdoor", GlassdoorScraper),
    ("jobteaser", JobTeaserScraper),
    ("cadremploi", CadremploiScraper),
    ("labonnealternance", LaBonneAlternanceScraper),
    ("chooseyourboss", ChooseYourBossScraper),
    ("walt", WaltScraper),
    ("lesjeudis", LesJeudisScraper),
    ("open_web", OpenWebScraper),
    ("web_search", WebSearchScraper),
]

def _get_scrapers_for_query(
    query: str,
    location: str,
    contract_filter: str,
    published_hours: int,
    enabled_sources: dict[str, bool] | None = None,
) -> list[BaseScraper]:
    """Instancie les scrapers activés pour une requête."""
    scrapers: list[BaseScraper] = []
    for key, cls in _SCRAPER_REGISTRY:
        if enabled_sources and not enabled_sources.get(key, True):
            continue
        scrapers.append(
            cls(
                query,
                location,
                contract_filter=contract_filter,
                published_hours=published_hours,
            )
        )
    return scrapers


def _run_scraper(scraper: BaseScraper) -> tuple[str, list[JobOffer], list[str]]:
    """Run a single scraper and cleanly close any thread-local Playwright browser."""
    try:
        offers = scraper.run()
        return (scraper.SOURCE_NAME, offers, scraper.errors)
    except Exception as exc:
        msg = f"{scraper.SOURCE_NAME} — erreur : {exc}"
        logger.error(msg, exc_info=True)
        return (scraper.SOURCE_NAME, [], [msg])
    finally:
        close_browser()


def scrape_single_query(args: dict[str, Any]) -> dict[str, Any]:
    """
    Worker function: scrape all sources for a single query in parallel.
    Runs in a separate process with its own browser instance.
    """
    query = args["query"]
    location = args["location"]
    contract_filter = args["contract_filter"]
    published_hours = args["published_hours"]
    enabled_sources = args.get("enabled_sources")

    logger.info("[Worker] Starting query: %s", query)

    scrapers = _get_scrapers_for_query(
        query, location, contract_filter, published_hours, enabled_sources
    )

    # Run all enabled scrapers concurrently in 1 wave with a strict 28s budget
    all_offers: list[JobOffer] = []
    scraper_stats: dict[str, int] = {}
    all_errors: list[str] = []

    if scrapers:
        workers = min(12, max(4, len(scrapers)))
        executor = ThreadPoolExecutor(max_workers=workers)
        future_to_scraper = {executor.submit(_run_scraper, s): s for s in scrapers}
        try:
            for future in as_completed(future_to_scraper, timeout=20.0):
                scraper_obj = future_to_scraper[future]
                try:
                    source_name, offers, errors = future.result(timeout=1.0)
                except Exception as exc:
                    source_name = scraper_obj.SOURCE_NAME
                    offers, errors = [], [f"{source_name} — erreur : {exc}"]
                scraper_stats[source_name] = scraper_stats.get(source_name, 0) + len(offers)
                all_offers.extend(offers)
                all_errors.extend(errors)
        except TimeoutError:
            for future, scraper_obj in future_to_scraper.items():
                if not future.done():
                    future.cancel()
                    msg = f"{scraper_obj.SOURCE_NAME} — timeout (20s)"
                    logger.warning("[Worker] %s", msg)
                    all_errors.append(msg)
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

    # Convert JobOffer objects to dicts for pickling
    offers_data = []
    for offer in all_offers:
        offers_data.append({
            "titre": offer.titre,
            "entreprise": offer.entreprise,
            "localisation": offer.localisation,
            "salaire": offer.salaire,
            "date_publication": offer.date_publication,
            "url": offer.url,
            "description": offer.description,
            "type_contrat": offer.type_contrat,
            "source": offer.source,
            "stack_detectee": offer.stack_detectee,
            "score": offer.score,
            "apply_url": offer.apply_url,
            "recruiter_email": offer.recruiter_email,
        })

    logger.info("[Worker] Completed query: %s — %d offers", query, len(offers_data))

    return {
        "query": query,
        "offers": offers_data,
        "stats": scraper_stats,
        "errors": all_errors,
    }