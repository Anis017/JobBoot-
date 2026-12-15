"""
Scraper Web Search — recherche large sur le web ouvert (DuckDuckGo, fallback Bing).

Comble les angles morts des boards codés en dur : pages carrières d'entreprises,
job boards non référencés dans le registry, ATS divers (Workday, SmartRecruiters…).
Les résultats sont des snippets de moteurs de recherche (titre + extrait + lien) :
couverture large, profondeur limitée — le scoring/déduplication du pipeline
s'en chargent ensuite comme pour les autres sources.
"""

import logging
import os
import re
from typing import Any
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import requests
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed

from scrapers.base import BaseScraper, JobOffer
from scrapers.page_extract import extract_job_posting
from utils import default_headers, is_safe_public_url, truncate

logger = logging.getLogger("job_scraper.scrapers.WebSearch")

_MAX_RESULTS = 25


def build_search_query(query: str, location: str, contract_filter: str = "") -> str:
    """Construit la requête moteur de recherche pour un poste donné."""
    parts = [query.strip(), location.strip()]
    contract = contract_filter.strip()
    if contract and contract.lower() not in query.lower():
        parts.append(contract)
    parts.append("offre emploi recrutement")
    return " ".join(p for p in parts if p)


def _unwrap_redirect(href: str) -> str:
    """Déplie les redirections DuckDuckGo (/l/?uddg=<url encodée>)."""
    if not href:
        return ""
    if href.startswith("//"):
        href = f"https:{href}"
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc:
        params = parse_qs(parsed.query)
        uddg = (params.get("uddg") or [""])[0]
        if uddg:
            return unquote(uddg)
    return href


def split_title_company(titre: str) -> tuple[str, str]:
    """Extrait un éventuel suffixe entreprise du titre ('Poste | Entreprise')."""
    parts = [p.strip() for p in re.split(r"\s[|\-–—]\s", titre) if p.strip()]
    if len(parts) >= 2 and len(parts[-1]) <= 35:
        return parts[0], parts[-1]
    return titre.strip(), ""


def parse_duckduckgo_html(html: str) -> list[dict[str, Any]]:
    """Parse la page HTML DuckDuckGo (a.result__a / a.result__snippet)."""
    soup = BeautifulSoup(html, "html.parser")
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for container in soup.select("div.result, div.results_links"):
        link_el = container.select_one("a.result__a")
        if not link_el:
            continue
        url = _unwrap_redirect(link_el.get("href", "") or "")
        titre = link_el.get_text(strip=True)
        if not titre or not url or url in seen:
            continue
        if "duckduckgo.com" in urlparse(url).netloc:
            continue
        seen.add(url)
        snippet_el = container.select_one("a.result__snippet, .result__snippet")
        description = snippet_el.get_text(" ", strip=True) if snippet_el else ""
        titre_clean, company = split_title_company(titre)
        results.append({
            "titre": titre_clean,
            "entreprise": company,
            "url": url,
            "description": truncate(description, 1200),
            "engine": "duckduckgo",
        })
        if len(results) >= _MAX_RESULTS:
            break
    return results


def parse_duckduckgo_lite_html(html: str) -> list[dict[str, Any]]:
    """Parse lite.duckduckgo.com (a.result-link / td.result-snippet)."""
    soup = BeautifulSoup(html, "html.parser")
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for link_el in soup.select("a.result-link"):
        url = _unwrap_redirect(link_el.get("href", "") or "")
        titre = link_el.get_text(strip=True)
        if not titre or not url or url in seen:
            continue
        if "duckduckgo.com" in urlparse(url).netloc:
            continue
        seen.add(url)
        snippet_el = link_el.find_next(class_="result-snippet")
        description = snippet_el.get_text(" ", strip=True) if snippet_el else ""
        titre_clean, company = split_title_company(titre)
        results.append({
            "titre": titre_clean,
            "entreprise": company,
            "url": url,
            "description": truncate(description, 1200),
            "engine": "duckduckgo_lite",
        })
        if len(results) >= _MAX_RESULTS:
            break
    return results


def parse_brave_json(data: dict[str, Any]) -> list[dict[str, Any]]:
    """Parse la réponse JSON Brave Search API (web.results)."""
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in ((data.get("web") or {}).get("results") or []):
        url = item.get("url", "") or ""
        titre = (item.get("title", "") or "").strip()
        if not titre or not url or url in seen:
            continue
        seen.add(url)
        titre_clean, company = split_title_company(titre)
        results.append({
            "titre": titre_clean,
            "entreprise": company,
            "url": url,
            "description": truncate(item.get("description", "") or "", 1200),
            "engine": "brave",
        })
        if len(results) >= _MAX_RESULTS:
            break
    return results


def parse_bing_html(html: str) -> list[dict[str, Any]]:
    """Parse les résultats Bing (ancien markup h2>a/p et nouveau markup sans h2)."""
    soup = BeautifulSoup(html, "html.parser")
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for container in soup.select("li.b_algo"):
        # Ancien markup : <h2><a href>titre</a></h2><p>snippet</p>
        link_el = container.select_one("h2 a")
        if link_el is None:
            # Nouveau markup (2025+) : pas de h2, le titre est le dernier <a> du résultat
            anchors = [a for a in container.select("a[href]") if a.get_text(strip=True)]
            if not anchors:
                continue
            link_el = anchors[-1]
        url = link_el.get("href", "") or ""
        titre = link_el.get_text(strip=True)
        if not titre or not url or url in seen:
            continue
        netloc = urlparse(url).netloc
        if "bing.com" in netloc or "microsoft.com" in netloc:
            continue
        seen.add(url)
        snippet_el = container.select_one("p")
        if snippet_el:
            description = snippet_el.get_text(" ", strip=True)
        else:
            # Nouveau markup : texte complet = cite + titre + snippet, on retire titre et cite
            description = container.get_text(" ", strip=True)
            description = description.replace(titre, " ", 1).strip()
            cite_el = container.select_one("a[href]")
            if cite_el is not None:
                cite_text = cite_el.get_text(" ", strip=True)
                if description.startswith(cite_text):
                    description = description[len(cite_text):].strip()
        titre_clean, company = split_title_company(titre)
        results.append({
            "titre": titre_clean,
            "entreprise": company,
            "url": url,
            "description": truncate(description, 1200),
            "engine": "bing",
        })
        if len(results) >= _MAX_RESULTS:
            break
    return results


class WebSearchScraper(BaseScraper):
    """Recherche web ouverte via DuckDuckGo (fallback Bing si peu de résultats)."""

    SOURCE_NAME = "WebSearch"

    def _fetch_engine(self, engine: str, query: str) -> list[dict[str, Any]]:
        timeout = 8
        if engine == "brave":
            api_key = os.getenv("BRAVE_SEARCH_API_KEY", "")
            if not api_key:
                return []
            resp = requests.get(
                "https://api.search.brave.com/res/v1/web/search",
                params={"q": query, "count": _MAX_RESULTS},
                headers={**default_headers(), "X-Subscription-Token": api_key, "Accept": "application/json"},
                timeout=timeout,
            )
            resp.raise_for_status()
            return parse_brave_json(resp.json())
        if engine == "duckduckgo_lite":
            url = f"https://lite.duckduckgo.com/lite/?q={quote_plus(query)}"
            parser = parse_duckduckgo_lite_html
        elif engine == "duckduckgo":
            url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
            parser = parse_duckduckgo_html
        else:  # bing
            url = f"https://www.bing.com/search?q={quote_plus(query)}&count=25"
            parser = parse_bing_html
        resp = requests.get(url, headers=default_headers(), timeout=timeout)
        resp.raise_for_status()
        return parser(resp.text)

    def search(self) -> list[dict[str, Any]]:
        query = build_search_query(self.query, self.location, self.contract_filter)
        results: list[dict[str, Any]] = []
        seen_urls: set[str] = set()

        engines = ["brave", "duckduckgo_lite", "bing", "duckduckgo"]
        for engine in engines:
            if results and len(results) >= 3:
                break
            try:
                found = self._fetch_engine(engine, query)
            except Exception as exc:
                msg = f"WebSearch ({engine}) — erreur : {exc}"
                self.logger.warning(msg)
                self.errors.append(msg)
                continue
            for item in found:
                if item["url"] not in seen_urls:
                    seen_urls.add(item["url"])
                    results.append(item)

        logger.info("WebSearch — %d résultat(s) pour '%s'.", len(results), query)
        self._enrich_results(results[:8])
        return results[:_MAX_RESULTS]

    def _enrich_results(self, items: list[dict[str, Any]]) -> None:
        """Enrichit les premiers résultats en fetchant leur page (JSON-LD/OG).

        Best-effort : en cas d'échec, le snippet du moteur de recherche est conservé.
        """
        def _fetch(item: dict[str, Any]) -> None:
            # Garde SSRF : ne fetch que des URLs publiques, a chaque redirect.
            if not is_safe_public_url(item["url"]):
                return
            try:
                current_url = item["url"]
                resp = None
                for _hop in range(4):
                    resp = requests.get(
                        current_url, headers=default_headers(), timeout=5, allow_redirects=False
                    )
                    if resp.status_code in (301, 302, 303, 307, 308):
                        location = resp.headers.get("Location", "") if hasattr(resp, "headers") else ""
                        if not location:
                            return
                        from urllib.parse import urljoin

                        next_url = urljoin(current_url, location)
                        if not is_safe_public_url(next_url):
                            return
                        current_url = next_url
                        continue
                    break
                if resp is None or resp.status_code != 200 or not resp.text:
                    return
                extracted = extract_job_posting(resp.text, current_url)
            except Exception:
                return
            if not extracted.get("titre"):
                return
            item["titre"] = extracted["titre"]
            if extracted.get("entreprise"):
                item["entreprise"] = extracted["entreprise"]
            if extracted.get("localisation"):
                item["localisation"] = extracted["localisation"]
            if extracted.get("type_contrat"):
                item["type_contrat"] = extracted["type_contrat"]
            if len(extracted.get("description", "")) > len(item.get("description", "")):
                item["description"] = extracted["description"]

        if not items:
            return
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [executor.submit(_fetch, item) for item in items]
            try:
                for fut in as_completed(futures, timeout=10):
                    fut.result()
            except TimeoutError:
                pass

    def _is_relevant(self, titre: str, description: str) -> bool:
        """Filtre le bruit des moteurs (dictionnaires, recettes…) : il faut du signal emploi."""
        title_lower = titre.lower()
        haystack = f"{titre} {description}".lower()
        words = [w for w in re.findall(r"[a-zàâäéèêëîïôöùûüç0-9+#]{3,}", self.query.lower())]
        title_hits = sum(1 for w in words if w in title_lower)
        if title_hits >= 2:
            return True
        if "alternance" in title_lower or "apprentissage" in title_lower:
            return True
        job_markers = ("alternance", "apprentissage", "recrutement", "recrute", "offre d'emploi")
        return title_hits >= 1 and any(m in haystack for m in job_markers)

    def parse(self, raw_data: list[dict[str, Any]]) -> list[JobOffer]:
        offers: list[JobOffer] = []
        for item in raw_data:
            if not item.get("titre"):
                continue
            if not self._is_relevant(item["titre"], item.get("description", "")):
                continue
            offers.append(JobOffer(
                titre=item["titre"],
                entreprise=item.get("entreprise", ""),
                localisation=item.get("localisation") or self.location or "",
                url=item.get("url", ""),
                apply_url=item.get("url", ""),
                description=truncate(item.get("description", ""), 1200),
                type_contrat=item.get("type_contrat") or self.contract_filter or "",
                source=self.SOURCE_NAME,
            ))
        return offers
