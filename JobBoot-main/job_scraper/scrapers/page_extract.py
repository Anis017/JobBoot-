"""
Extraction structurée d'une page offre d'emploi inconnue.

Priorité : JSON-LD schema.org JobPosting (présent sur la majorité des pages
carrières modernes : Lever, Greenhouse, Workday, SmartRecruiters…), puis
OpenGraph (og:title / og:site_name), puis <h1> + paragraphes.
Fonctions pures (HTML en entrée, dict en sortie) : testables sans réseau.
"""

import json
import re
from typing import Any

from bs4 import BeautifulSoup


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _strip_html(fragment: str) -> str:
    return _clean(BeautifulSoup(fragment or "", "html.parser").get_text(" ", strip=True))


def _find_jobposting(node: Any) -> dict[str, Any] | None:
    if isinstance(node, dict):
        node_type = str(node.get("@type", "")).lower()
        if "jobposting" in node_type:
            return node
        for value in node.values():
            found = _find_jobposting(value)
            if found:
                return found
    elif isinstance(node, list):
        for item in node:
            found = _find_jobposting(item)
            if found:
                return found
    return None


def _location_from_jobposting(posting: dict[str, Any]) -> str:
    raw = posting.get("jobLocation") or {}
    if isinstance(raw, list):
        raw = raw[0] if raw else {}
    if not isinstance(raw, dict):
        return _clean(str(raw))
    if raw.get("name"):
        return _clean(str(raw["name"]))
    address = raw.get("address") or {}
    if isinstance(address, dict):
        parts = [address.get("addressLocality"), address.get("addressRegion"), address.get("addressCountry")]
        return ", ".join(_clean(str(p)) for p in parts if p)
    return _clean(str(address))


def _employment_type(posting: dict[str, Any]) -> str:
    raw = posting.get("employmentType") or ""
    if isinstance(raw, list):
        return ", ".join(str(x) for x in raw)
    return str(raw)


def extract_job_posting(html: str, url: str = "") -> dict[str, Any]:
    """Extrait titre/entreprise/localisation/contrat/description d'une page offre."""
    if not html:
        return {}
    soup = BeautifulSoup(html, "html.parser")

    # 1) JSON-LD JobPosting (source la plus fiable)
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or "")
        except (ValueError, TypeError):
            continue
        posting = _find_jobposting(data)
        if posting:
            org = posting.get("hiringOrganization") or {}
            company = _clean(str(org.get("name", ""))) if isinstance(org, dict) else _clean(str(org))
            return {
                "titre": _clean(str(posting.get("title", ""))),
                "entreprise": company,
                "localisation": _location_from_jobposting(posting),
                "type_contrat": _employment_type(posting),
                "description": _strip_html(str(posting.get("description", "")))[:2000],
            }

    # 2) OpenGraph + <h1>
    def _meta(property_name: str) -> str:
        tag = soup.select_one(f'meta[property="{property_name}"], meta[name="{property_name}"]')
        return _clean(tag.get("content", "")) if tag else ""

    h1 = soup.select_one("h1")
    titre = _clean(h1.get_text(" ", strip=True)) if h1 else _meta("og:title")
    description = _meta("og:description") or _meta("description")
    if len(description) < 120:
        paragraphs = [_clean(p.get_text(" ", strip=True)) for p in soup.select("p")]
        body_text = " ".join(p for p in paragraphs if len(p) > 40)
        if len(body_text) > len(description):
            description = body_text[:2000]

    return {
        "titre": titre,
        "entreprise": _meta("og:site_name"),
        "localisation": "",
        "type_contrat": "",
        "description": description[:2000],
    }
