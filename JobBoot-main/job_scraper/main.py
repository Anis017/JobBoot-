"""
Point d'entrée principal du scraper de veille d'offres d'emploi.
Version parallélisée avec ProcessPoolExecutor pour performance.
"""

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable

from utils import setup_logging

logger = setup_logging()

from config import CVData, SearchContext, extract_cv, load_context  # noqa: E402
from deduplication import deduplicate  # noqa: E402
from scoring import score_offers  # noqa: E402
from scraper_worker import scrape_single_query  # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CV_PATH = os.path.join(BASE_DIR, "..", "cv.pdf")
CONTEXT_PATH = os.path.join(BASE_DIR, "..", "context.json")
OUTPUT_DIR = os.path.join(BASE_DIR, "..", "output")

BANNER = r"""
     JobBoot Scraper - Parallel Version
"""

MAX_WORKERS = int(os.getenv("SCRAPER_MAX_WORKERS", "4"))


def _deduplicate_queries(postes: list[str]) -> list[str]:
    """Remove near-duplicate queries to avoid redundant scraping."""
    seen = set()
    unique = []
    for poste in postes:
        # Normalize: lowercase, remove accents, split into keywords
        normalized = poste.lower()
        normalized = normalized.replace("é", "e").replace("è", "e").replace("ê", "e")
        normalized = normalized.replace("à", "a").replace("â", "a")
        normalized = normalized.replace("î", "i").replace("ô", "o").replace("ù", "u")
        keywords = frozenset(normalized.split())
        
        # Check if this query is too similar to an existing one
        is_duplicate = False
        for seen_kw in seen:
            # If 70%+ keyword overlap, consider duplicate
            overlap = len(keywords & seen_kw) / max(len(keywords), len(seen_kw))
            if overlap > 0.7:
                is_duplicate = True
                break
        
        if not is_duplicate:
            seen.add(keywords)
            unique.append(poste)
    
    return unique


def run_pipeline(
    cv_data: CVData,
    context: SearchContext,
    max_queries: int | None = None,
    enrich_descriptions: bool = True,
    on_progress: Callable[[str], None] | None = None,
    max_workers: int = MAX_WORKERS,
) -> tuple[list, dict[str, int], list[str], int]:
    """
    Exécute le pipeline parallèle :
    - Lance plusieurs processus workers pour scraper en parallèle
    - Chaque worker gère une requête (poste) avec toutes ses sources
    - Agrège résultats → dédup → enrichissement LinkedIn → scoring → tri
    """
    postes = context.postes_cibles or [context.poste_cible]
    effective_max_queries = max_queries if (max_queries is not None and max_queries > 0) else int(os.getenv("SCRAPER_MAX_QUERIES", "6"))
    postes = postes[:effective_max_queries]

    # Deduplicate similar queries
    original_count = len(postes)
    postes = _deduplicate_queries(postes)
    logger.info("Requêtes dédupliquées: %d → %d", original_count, len(postes))

    logger.info("=" * 60)
    logger.info("DÉMARRAGE VEILLE PARALLÈLE — %d postes, %d workers max", len(postes), max_workers)
    logger.info("=" * 60)

    contract_filter = ", ".join(context.type_contrat)
    published_hours = context.publie_dans_les_dernieres_heures
    enabled_sources = context.sources_scraping if context.sources_scraping else None

    # Prepare tasks for workers
    tasks = [
        {
            "query": poste,
            "location": context.localisation,
            "contract_filter": contract_filter,
            "published_hours": published_hours,
            "enabled_sources": enabled_sources,
        }
        for poste in postes
    ]

    all_offers: list = []
    all_errors: list[str] = []
    scraper_stats: dict[str, int] = {}
    total_raw = 0

    # Execute in parallel (max 3 concurrent queries so 6 queries finish in 2 fast waves < 45s)
    executor = ThreadPoolExecutor(max_workers=max(1, min(3, max_workers, len(tasks))))
    future_to_query = {executor.submit(scrape_single_query, task): task["query"] for task in tasks}
    try:
        for future in as_completed(future_to_query, timeout=48.0):
            query = future_to_query[future]
            try:
                result = future.result(timeout=1.0)
                logger.info("POSTE terminé: %s — %d offres", query, len(result["offers"]))
                if on_progress:
                    on_progress(f"Terminé: {query} ({len(result['offers'])} offres)")

                # Convert dicts back to JobOffer objects
                from scrapers.base import JobOffer
                for offer_data in result["offers"]:
                    offer = JobOffer(**offer_data)
                    all_offers.append(offer)

                for src, count in result["stats"].items():
                    scraper_stats[src] = scraper_stats.get(src, 0) + count
                all_errors.extend(result["errors"])
                total_raw += len(result["offers"])

            except Exception as exc:
                msg = f"Worker error for '{query}': {exc}"
                logger.error(msg, exc_info=True)
                all_errors.append(msg)
    except TimeoutError:
        for future, query in future_to_query.items():
            if not future.done():
                future.cancel()
                msg = f"Query '{query}' timed out after 48s"
                logger.warning(msg)
                all_errors.append(msg)
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    logger.info("Tous workers terminés. Total brut: %d offres", total_raw)

    # Déduplication
    unique_raw = deduplicate(all_offers)
    logger.info("Après déduplication: %d offres uniques", len(unique_raw))

    # Enrichissement LinkedIn (parallélisé avec budget strict pour rester < 1 min)
    if enrich_descriptions and unique_raw:
        from scrapers.linkedin import enrich_linkedin_descriptions
        enrich_linkedin_descriptions(unique_raw, max_fetch=10)

    # Scoring
    scored_offers = score_offers(unique_raw, cv_data, context)
    scored_offers.sort(key=lambda o: o.score, reverse=True)

    logger.info("Pipeline terminé: %d offres scorées (seuil %d%%)", len(scored_offers), context.score_minimum)
    return scored_offers, scraper_stats, all_errors, total_raw


def main() -> None:
    """Orchestre l'ensemble du pipeline CLI de veille emploi (version parallèle)."""
    print(BANNER)
    start_time = time.time()

    logger.info("=" * 60)
    logger.info("DÉMARRAGE DE LA VEILLE EMPLOI (PARALLÈLE)")
    logger.info("=" * 60)

    cv_path = os.path.abspath(CV_PATH)
    context_path = os.path.abspath(CONTEXT_PATH)

    if not os.path.isfile(cv_path):
        logger.error("Fichier CV introuvable : %s", cv_path)
        print(f"\n[ERREUR] Fichier cv.pdf introuvable à : {cv_path}")
        sys.exit(1)

    if not os.path.isfile(context_path):
        logger.error("Fichier de contexte introuvable : %s", context_path)
        print(f"\n[ERREUR] Fichier context.json introuvable à : {context_path}")
        sys.exit(1)

    cv_data = extract_cv(cv_path)
    context = load_context(context_path)

    unique_offers, scraper_stats, all_errors, total_raw = run_pipeline(cv_data, context)

    logger.info(
        "Pipeline : %d brutes → %d uniques retenues (>=%d%%)",
        total_raw, len(unique_offers), context.score_minimum,
    )

    if not total_raw:
        logger.warning("Aucune offre récupérée. Vérifiez votre connexion ou vos paramètres.")
        print("\n⚠️  Aucune offre récupérée. Le rapport sera vide.")

    from drive_upload import upload_to_drive
    from excel_export import export_to_excel

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    excel_path = export_to_excel(
        unique_offers, scraper_stats, all_errors, output_dir=OUTPUT_DIR
    )
    print(f"\n📄 Fichier Excel généré : {os.path.abspath(excel_path)}")

    print("\n☁️  Upload vers Google Drive…")
    share_url = upload_to_drive(os.path.abspath(excel_path))
    if share_url:
        print(f"\n🔗 Lien partageable : {share_url}")
    else:
        print(
            "\n⚠️  Upload Drive ignoré (credentials non configurées). "
            "Consultez le README."
        )

    elapsed = time.time() - start_time
    print("\n" + "=" * 50)
    print(f"  ✅ Veille terminée en {elapsed:.1f}s")
    print(f"  📊 {len(unique_offers)} offre(s) retenue(s) / {total_raw} scrapée(s)")
    if unique_offers:
        best = unique_offers[0]
        print(f"  🏆 Meilleure offre : {best.titre} @ {best.entreprise} ({best.score}%)")
    print("=" * 50)


if __name__ == "__main__":
    main()