"""
Chargement et validation des fichiers d'entrée :
  - cv.pdf       → extraction des informations du candidat via pdfplumber
  - context.json → paramètres de recherche (format plat ou enrichi)
"""

import io
import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any

import pdfplumber
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("job_scraper.config")

# ---------------------------------------------------------------------------
# Modèles de données
# ---------------------------------------------------------------------------


@dataclass
class CVData:
    """Informations extraites du CV."""
    nom: str = ""
    competences: list[str] = field(default_factory=list)
    stack_technique: list[str] = field(default_factory=list)
    experiences: list[str] = field(default_factory=list)
    formations: list[str] = field(default_factory=list)
    certifications: list[str] = field(default_factory=list)
    langues: list[str] = field(default_factory=list)
    texte_brut: str = ""


@dataclass
class SearchContext:
    """Paramètres de recherche issus de context.json."""
    poste_cible: str = ""
    postes_cibles: list[str] = field(default_factory=list)
    niveau: str = "junior"
    localisation: str = "Île-de-France"
    remote: list[str] = field(default_factory=lambda: ["hybrid"])
    salaire_min: int = 0
    type_contrat: list[str] = field(default_factory=lambda: ["CDI"])
    mots_cles_positifs: list[str] = field(default_factory=list)
    mots_cles_negatifs: list[str] = field(default_factory=list)
    entreprises_cibles: list[str] = field(default_factory=list)
    entreprises_secondaires: list[str] = field(default_factory=list)
    secteurs: list[str] = field(default_factory=list)
    exclure_entreprises: list[str] = field(default_factory=list)
    score_minimum: int = 60
    sources_scraping: dict[str, bool] = field(default_factory=dict)
    publie_dans_les_dernieres_heures: int = 168
    ignorer_offres_sans_mention_alternance: bool = False
    scoring_weights: dict[str, int] = field(default_factory=dict)
    scoring_bonus: dict[str, int] = field(default_factory=dict)
    scoring_malus: dict[str, int] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Extraction du CV
# ---------------------------------------------------------------------------

_SECTION_PATTERNS: dict[str, re.Pattern[str]] = {
    "competences": re.compile(
        r"(comp[eé]tences|skills|savoir[- ]faire)", re.IGNORECASE
    ),
    "experiences": re.compile(
        r"(exp[eé]riences?|parcours|employment)", re.IGNORECASE
    ),
    "formations": re.compile(
        r"(formations?|education|dipl[oô]mes?|cursus)", re.IGNORECASE
    ),
    "certifications": re.compile(
        r"(certifications?|accr[eé]ditations?)", re.IGNORECASE
    ),
    "langues": re.compile(
        r"(langues?|languages?)", re.IGNORECASE
    ),
}

_TECH_KEYWORDS = {
    "java", "python", "javascript", "typescript", "angular", "react", "vue",
    "spring", "spring boot", "django", "flask", "fastapi", "node.js", "nodejs",
    "docker", "kubernetes", "k8s", "aws", "azure", "gcp", "git", "github",
    "gitlab", "jenkins", "ci/cd", "terraform", "ansible", "linux", "sql",
    "postgresql", "mysql", "mongodb", "redis", "kafka", "rabbitmq",
    "microservices", "rest", "graphql", "html", "css", "sass", "tailwind",
    "jira", "confluence", "trello", "notion", "agile", "scrum", "kanban",
    "devops", "maven", "gradle", ".net", "c#", "c++", "go", "rust", "php",
    "laravel", "symfony", "elasticsearch", "kibana", "grafana", "prometheus",
    "power bi", "tableau", "excel", "powerpoint", "sap", "erp", "crm",
    "salesforce", "dynamics", "hubspot", "amoa", "amoe", "pmo",
    "business analyst", "data analyst", "product owner", "scrum master",
    "machine learning", "r",
}


def _contains_kw_boundary(text_lower: str, kw: str) -> bool:
    """Vérifie la présence d'un mot-clé technique avec frontières de mots."""
    pattern = rf"(?<![a-z0-9]){re.escape(kw.lower())}(?![a-z0-9])"
    return bool(re.search(pattern, text_lower))


def _parse_cv_from_pdf(pdf_obj: Any) -> CVData:
    """Parse un document pdfplumber ouvert en CVData."""
    cv = CVData()
    pages_text: list[str] = []

    for page in pdf_obj.pages:
        text = page.extract_text() or ""
        pages_text.append(text)

    cv.texte_brut = full_text = "\n".join(pages_text)
    lines = full_text.splitlines()

    for line in lines:
        stripped = line.strip()
        if stripped and len(stripped.split()) <= 5:
            cv.nom = stripped
            break

    text_lower = full_text.lower()
    cv.stack_technique = sorted(
        kw for kw in _TECH_KEYWORDS if _contains_kw_boundary(text_lower, kw)
    )

    current_section: str | None = None
    section_buffer: list[str] = []

    def _flush() -> None:
        if current_section and section_buffer:
            content = [ln.strip() for ln in section_buffer if ln.strip()]
            setattr(cv, current_section, content)

    for line in lines:
        matched = False
        for section_name, pattern in _SECTION_PATTERNS.items():
            if pattern.search(line):
                _flush()
                current_section = section_name
                section_buffer = []
                matched = True
                break
        if not matched and current_section:
            section_buffer.append(line)

    _flush()
    return cv


def extract_cv(pdf_path: str) -> CVData:
    """Extrait les informations du CV depuis un fichier PDF sur disque."""
    if not os.path.isfile(pdf_path):
        logger.error("Fichier CV introuvable : %s", pdf_path)
        raise FileNotFoundError(f"CV introuvable : {pdf_path}")

    with pdfplumber.open(pdf_path) as pdf:
        cv = _parse_cv_from_pdf(pdf)

    logger.info(
        "CV extrait — nom='%s', %d compétences, stack=%s",
        cv.nom, len(cv.competences), cv.stack_technique[:8],
    )
    return cv


def extract_cv_from_bytes(pdf_bytes: bytes) -> CVData:
    """Extrait les informations d'un CV PDF fourni en mémoire (SaaS upload)."""
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        return _parse_cv_from_pdf(pdf)


# ---------------------------------------------------------------------------
# Chargement du contexte
# ---------------------------------------------------------------------------

def _deep_get(data: dict[str, Any], *keys: str, default: Any = None) -> Any:
    """Cherche une valeur par plusieurs chemins possibles (clé racine ou imbriquée)."""
    for key in keys:
        parts = key.split(".")
        val: Any = data
        for part in parts:
            if isinstance(val, dict):
                val = val.get(part)
            else:
                val = None
                break
        if val is not None:
            return val
    return default


def _as_str_list(val: Any) -> list[str]:
    """Normalise une valeur string/list en liste de chaînes non vides."""
    if val is None:
        return []
    if isinstance(val, list):
        return [str(v).strip() for v in val if str(v).strip()]
    if isinstance(val, str):
        return [val.strip()] if val.strip() else []
    return [str(val)]


def parse_context_dict(raw: dict[str, Any]) -> SearchContext:
    """Parse un dictionnaire de contexte (issu de context.json ou BDD SaaS)."""
    poste_raw = _deep_get(
        raw, "poste_cible", "recherche.postes_cibles", "recherche.poste_cible", default=""
    )
    if isinstance(poste_raw, list):
        postes_cibles = _as_str_list(poste_raw)
        poste_cible = postes_cibles[0] if postes_cibles else ""
    else:
        poste_cible = str(poste_raw).strip()
        postes_cibles = [poste_cible] if poste_cible else []

    primary_companies = (
        _as_str_list(_deep_get(raw, "entreprises_cibles"))
        + _as_str_list(_deep_get(raw, "entreprises_cibles_prioritaires"))
        + _as_str_list(_deep_get(raw, "entreprises_bac3_friendly_prioritaires"))
    )
    primary_companies = list(dict.fromkeys(primary_companies))

    secondary_companies = _as_str_list(
        _deep_get(raw, "entreprises_cibles_secondaires", default=[])
    )

    mots_positifs = _as_str_list(_deep_get(raw, "mots_cles_positifs", default=[]))
    competences_extra = _as_str_list(_deep_get(raw, "competences", default=[]))
    mots_positifs = list(dict.fromkeys(mots_positifs + competences_extra))

    scoring_cfg = raw.get("scoring") if isinstance(raw.get("scoring"), dict) else {}
    notif_cfg = raw.get("notifications") if isinstance(raw.get("notifications"), dict) else {}
    filtres_cfg = raw.get("filtres_scraping") if isinstance(raw.get("filtres_scraping"), dict) else {}

    return SearchContext(
        poste_cible=poste_cible,
        postes_cibles=postes_cibles,
        niveau=str(_deep_get(raw, "niveau", "recherche.niveau", default="junior")).strip().lower(),
        localisation=str(
            _deep_get(raw, "localisation", "recherche.localisation", default="Île-de-France")
        ).strip(),
        remote=_as_str_list(_deep_get(raw, "remote", "recherche.remote", default=["hybrid"])),
        salaire_min=int(_deep_get(raw, "salaire_min", "recherche.salaire_min_annuel", default=0) or 0),
        type_contrat=_as_str_list(
            _deep_get(raw, "type_contrat", "recherche.type_contrat", default=["CDI"])
        ) or ["CDI"],
        mots_cles_positifs=mots_positifs,
        mots_cles_negatifs=_as_str_list(_deep_get(raw, "mots_cles_negatifs", default=[])),
        entreprises_cibles=primary_companies,
        entreprises_secondaires=secondary_companies,
        secteurs=_as_str_list(_deep_get(raw, "secteurs", "secteurs_preferes", default=[])),
        exclure_entreprises=_as_str_list(
            _deep_get(raw, "exclure_entreprises", "entreprises_exclues", default=[])
        ),
        score_minimum=int(
            _deep_get(raw, "score_minimum", "scoring.score_minimum_affichage", default=60) or 60
        ),
        sources_scraping={
            str(k): bool(v)
            for k, v in (raw.get("sources_scraping") or {}).items()
        } if isinstance(raw.get("sources_scraping"), dict) else {},
        publie_dans_les_dernieres_heures=int(
            filtres_cfg.get("publie_dans_les_dernieres_heures", 168) or 168
        ),
        ignorer_offres_sans_mention_alternance=bool(
            notif_cfg.get("ignorer_offres_sans_mention_alternance", False)
        ),
        scoring_weights={
            str(k): int(v) for k, v in (scoring_cfg.get("poids") or {}).items()
        } if isinstance(scoring_cfg.get("poids"), dict) else {},
        scoring_bonus={
            str(k): int(v) for k, v in (scoring_cfg.get("bonus") or {}).items()
        } if isinstance(scoring_cfg.get("bonus"), dict) else {},
        scoring_malus={
            str(k): int(v) for k, v in (scoring_cfg.get("malus") or {}).items()
        } if isinstance(scoring_cfg.get("malus"), dict) else {},
    )


def load_context(json_path: str) -> SearchContext:
    """Charge et valide le fichier context.json."""
    if not os.path.isfile(json_path):
        logger.error("Fichier de contexte introuvable : %s", json_path)
        raise FileNotFoundError(f"Contexte introuvable : {json_path}")

    with open(json_path, encoding="utf-8") as fh:
        raw: dict[str, Any] = json.load(fh)

    ctx = parse_context_dict(raw)
    logger.info(
        "Contexte chargé — poste='%s' (%d postes), localisation='%s', niveau='%s', contrats=%s, entreprises_cibles=%d",
        ctx.poste_cible, len(ctx.postes_cibles), ctx.localisation,
        ctx.niveau, ctx.type_contrat, len(ctx.entreprises_cibles),
    )
    return ctx
