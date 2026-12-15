"""
Algorithme de scoring : calcule un score de matching (0–100)
entre une offre d'emploi et le profil du candidat + contexte de recherche.

Prend en charge :
  - Les niveaux alternant / junior / confirmé / senior
  - Le filtrage strict alternance (apprentissage / professionnalisation)
  - La détection de stack par frontières de mots (évite les faux positifs sur 'IT', 'R', 'C')
  - Les entreprises cibles prioritaires + secondaires (dont entreprises_bac3_friendly_prioritaires)
  - Les compétences extraites du CV (cv_data.stack_technique)
  - Une explication détaillée du score pour le SaaS
"""

import logging
import re
from typing import Any

from config import CVData, SearchContext
from scrapers.base import JobOffer
from utils import normalize

logger = logging.getLogger("job_scraper.scoring")

_SENIOR_PATTERNS = re.compile(
    r"(?:\b(?:5|6|7|8|9|10)\+?\s*ans?\b|\bsenior\b|\blead\b|\bprincipal\b|"
    r"\bexpert\b|\bmanager\b|\bdirecteur\b|\bvp\b|\bhead\s+of\b|"
    r"\bexp[eé]riment[eé]\b|\bconfirm[eé]\b)",
    re.IGNORECASE,
)
_JUNIOR_PATTERNS = re.compile(
    r"(?:\bjunior\b|\bd[eé]butant\b|\b0[- ]?[12]\s*ans?\b|\bgraduate\b|"
    r"sortie d['’]école|jeune dipl[oô]m[eé]|\bfirst job\b)",
    re.IGNORECASE,
)
_ALTERNANCE_PATTERNS = re.compile(
    r"(?:\balternance\b|\balternant(?:e)?\b|\bapprentissage\b|\bapprenti(?:e)?\b|"
    r"contrat\s+d['’]apprentissage|contrat\s+de\s+professionnalisation|"
    r"\bcontrat\s+pro\b|\bwork[- ]study\b|\bapprenticeship\b)",
    re.IGNORECASE,
)
_NON_ALTERNANCE_ONLY_PATTERNS = re.compile(
    r"(?:\bcdi\s+uniquement\b|\bcdd\s+uniquement\b|\bstage\s+uniquement\b|"
    r"\bfreelance\s+uniquement\b|\bsans\s+alternance\b|\balternance\s+non\s+propos[eé]e\b)",
    re.IGNORECASE,
)
_BAC4_5_EXIGE_PATTERNS = re.compile(
    r"(?:\bbac\s*\+\s*[45]\b|\bmaster\b|\bmba\b|\bm1\s*/\s*m2\b|"
    r"dipl[oô]me\s+d['’]ing[eé]nieur|\bgrande\s+[eé]cole\b)",
    re.IGNORECASE,
)
_BAC3_ACCEPTE_PATTERNS = re.compile(
    r"(?:\bbac\s*\+\s*3\b|\bbachelor\b|\blicence\b|bac\s*\+\s*3\s+accept[eé])",
    re.IGNORECASE,
)

_IDF_PATTERNS = re.compile(
    r"(?:[iî]le[- ]de[- ]france|\bidf\b|\bparis\b|\b92\b|\b93\b|\b94\b|\b95\b|\b78\b|\b91\b|\b77\b|"
    r"hauts[- ]de[- ]seine|seine[- ]saint[- ]denis|val[- ]de[- ]marne|"
    r"la d[eé]fense|boulogne|nanterre|levallois|issy|courbevoie|"
    r"montreuil|saint[- ]denis|saint[- ]ouen|ivry|cr[eé]teil|versailles|"
    r"neuilly|puteaux|vincennes|charenton)",
    re.IGNORECASE,
)

_REMOTE_PATTERNS = re.compile(
    r"(?:\bremote\b|\bt[eé]l[eé]travail\b|full[- ]remote|100\s*%\s*remote|"
    r"travail [àa] distance|\bhybride\b|\bhybrid\b)",
    re.IGNORECASE,
)

_GRADUATE_PATTERN = re.compile(
    r"\bgraduate\b|programme\s+graduate", re.IGNORECASE
)

_GENERIC_CONTRACT_TOKENS = {
    "alternance", "contrat d'apprentissage", "contrat de professionnalisation",
    "alternant", "cdi", "cdd", "stage", "freelance", "interim",
}


def _keyword_in_text(keyword: str, text_norm: str) -> bool:
    """Vérifie si `keyword` apparaît en tant que mot/expression complète dans `text_norm`."""
    kw_norm = normalize(keyword)
    if not kw_norm:
        return False
    pattern = rf"(?<![a-z0-9]){re.escape(kw_norm)}(?![a-z0-9])"
    return bool(re.search(pattern, text_norm))


def _detect_stack(text: str, keywords: list[str]) -> list[str]:
    """Renvoie les mots-clés techniques détectés dans le texte de l'offre."""
    text_norm = normalize(text)
    found: list[str] = []
    for kw in keywords:
        if _keyword_in_text(kw, text_norm):
            found.append(kw)
    return found


def _extract_salary(salary_text: str) -> int | None:
    """Extrait un montant de salaire annuel brut à partir du texte."""
    if not salary_text:
        return None
    numbers = re.findall(r"(\d[\d\s]*\d|\d+)", salary_text.replace(" ", ""))
    if not numbers:
        return None
    values = [int(n.replace(" ", "")) for n in numbers if int(n.replace(" ", "")) > 1000]
    if not values:
        return None
    max_val = max(values)
    if max_val < 10_000:
        max_val *= 12
    return max_val


def explain_score(
    offre: JobOffer, cv_data: CVData, context: SearchContext
) -> tuple[int, dict[str, Any]]:
    """
    Calcule un score de pertinence (0–100) et renvoie le détail par critère.
    """
    score = 0
    breakdown: dict[str, Any] = {}
    full_text = f"{offre.titre} {offre.description} {offre.entreprise}".strip()
    full_norm = normalize(full_text)
    title_norm = normalize(offre.titre)

    # --- 1. Stack technique + mots-clés (40 pts max) ---
    # Combine les mots-clés du contexte et la stack extraite du CV (dédup insensible à la casse)
    skill_keywords: list[str] = []
    seen_kw_norm: set[str] = set()
    for kw in context.mots_cles_positifs + cv_data.stack_technique:
        kw_norm = normalize(kw)
        if not kw_norm or kw_norm in _GENERIC_CONTRACT_TOKENS or kw_norm in seen_kw_norm:
            continue
        seen_kw_norm.add(kw_norm)
        skill_keywords.append(kw)
    matched_stack = _detect_stack(full_text, skill_keywords)
    offre.stack_detectee = matched_stack
    stack_pts = min(len(matched_stack) * 10, 40)
    score += stack_pts
    breakdown["stack"] = stack_pts

    # --- 2. Pertinence de l'intitulé de poste (jusqu'à +15 pts bonus implicite si titre match) ---
    poste_pts = 0
    for poste in context.postes_cibles:
        poste_words = [
            w for w in normalize(poste).split()
            if len(w) >= 3 and w not in {"de", "des", "du", "et", "en", "it", "junior", "alternant"}
        ]
        if poste_words and sum(1 for w in poste_words if _keyword_in_text(w, title_norm)) >= min(2, len(poste_words)):
            poste_pts = 10
            break
    score += poste_pts
    breakdown["poste"] = poste_pts

    # --- 3. Niveau d'expérience (20 pts) ---
    niveau_pts = 0
    niveau = normalize(context.niveau)
    is_senior = bool(_SENIOR_PATTERNS.search(full_text))
    is_junior = bool(_JUNIOR_PATTERNS.search(full_text))
    is_alternance = bool(_ALTERNANCE_PATTERNS.search(f"{offre.type_contrat} {full_text}"))

    if niveau in {"alternant", "alternance", "apprenti"}:
        if is_alternance and not is_senior:
            niveau_pts = 20
        elif is_junior and not is_senior:
            niveau_pts = 12
        elif not is_senior:
            niveau_pts = 5
        else:
            # Pénalité forte si le poste cible senior/manager/confirmé alors qu'on cherche une alternance
            niveau_pts = context.scoring_malus.get("poste_senior", -20)
    elif niveau == "junior":
        if is_junior or is_alternance:
            niveau_pts = 20
        elif not is_senior:
            niveau_pts = 10
    elif niveau in {"confirme", "confirmé"}:
        niveau_pts = 15 if not is_senior else 5
    elif niveau == "senior":
        niveau_pts = 20 if is_senior else 10

    score += niveau_pts
    breakdown["niveau"] = niveau_pts

    # --- 4. Localisation (15 pts) ---
    loc_pts = 0
    offre_loc_text = f"{offre.localisation} {offre.description}"
    loc_norm = normalize(context.localisation)
    if loc_norm in {"france", "toute la france", "all"}:
        loc_pts = 15 if offre.localisation else 10
    elif _IDF_PATTERNS.search(offre_loc_text) and "ile-de-france" in loc_norm:
        loc_pts = 15
    elif loc_norm and loc_norm in normalize(offre.localisation):
        loc_pts = 15
    elif _REMOTE_PATTERNS.search(offre_loc_text):
        loc_pts = 10
    score += loc_pts
    breakdown["localisation"] = loc_pts

    # --- 5. Type de contrat (20 pts ou malus strict alternance) ---
    contrat_pts = 0
    contrat_text = normalize(f"{offre.type_contrat} {offre.titre} {offre.description}")
    wanted_contracts = [normalize(c) for c in context.type_contrat]
    wants_alternance = any(
        w in {"alternance", "apprentissage", "professionnalisation", "alternant"}
        for w in wanted_contracts
    )

    if wants_alternance:
        explicit_non_alt = bool(_NON_ALTERNANCE_ONLY_PATTERNS.search(contrat_text))
        contract_field_norm = normalize(offre.type_contrat)
        explicit_other_contract_field = bool(
            contract_field_norm
            and any(k in contract_field_norm for k in ("cdi", "cdd", "stage", "freelance", "interim"))
            and not _ALTERNANCE_PATTERNS.search(contract_field_norm)
        )
        title_is_stage = bool(re.search(r"^\s*stage\b|\bstage\s+[-–—:]|\bstage\s+de\s+fin\b", title_norm))

        if is_alternance and not explicit_non_alt and not explicit_other_contract_field and not title_is_stage:
            contrat_pts = context.scoring_bonus.get("mentionne_explicitement_alternance", 20)
        elif explicit_non_alt or explicit_other_contract_field or title_is_stage:
            contrat_pts = context.scoring_malus.get("pas_alternance", -100)
        elif context.ignorer_offres_sans_mention_alternance:
            contrat_pts = context.scoring_malus.get("pas_alternance", -100)
        else:
            contrat_pts = -20
    else:
        contract_scores = {
            "cdi": 15,
            "alternance": 15,
            "contrat d'apprentissage": 15,
            "contrat de professionnalisation": 15,
            "graduate": 15,
            "programme graduate": 15,
            "cdd": 8,
            "interim": 5,
            "freelance": 3,
            "stage": 5,
        }
        contrat_detected = False
        for ct in wanted_contracts:
            if _keyword_in_text(ct, contrat_text):
                contrat_pts = contract_scores.get(ct, 12)
                contrat_detected = True
                break
        if not contrat_detected:
            if _keyword_in_text("cdi", contrat_text):
                contrat_pts = 15
                contrat_detected = True
            elif _keyword_in_text("cdd", contrat_text):
                contrat_pts = 8
                contrat_detected = True
        if not contrat_detected and not offre.type_contrat.strip():
            contrat_pts = 5

    score += contrat_pts
    breakdown["contrat"] = contrat_pts

    # --- 6. Salaire (10 pts) ---
    sal_pts = 0
    if context.salaire_min > 0 and offre.salaire:
        salary_value = _extract_salary(offre.salaire)
        if salary_value and salary_value >= context.salaire_min:
            sal_pts = 10
        elif salary_value:
            sal_pts = 5
    elif not offre.salaire:
        sal_pts = 5
    score += sal_pts
    breakdown["salaire"] = sal_pts

    # --- 7. Bonus & Malus métier / entreprises ---
    bonus_pts = 0
    company_norm = normalize(offre.entreprise)

    if company_norm and context.entreprises_cibles:
        for ent in context.entreprises_cibles:
            ent_clean = normalize(re.sub(r"\([^)]*\)", "", ent))
            if ent_clean and ent_clean in company_norm:
                bonus_pts += context.scoring_bonus.get("entreprise_bac3_friendly", 15)
                break

    if company_norm and context.entreprises_secondaires:
        for ent in context.entreprises_secondaires:
            ent_clean = normalize(re.sub(r"\([^)]*\)", "", ent))
            if ent_clean and ent_clean in company_norm:
                bonus_pts += context.scoring_bonus.get("entreprise_cible_secondaire", 5)
                break

    if _GRADUATE_PATTERN.search(full_text) and not wants_alternance:
        bonus_pts += 10

    if niveau in {"alternant", "alternance", "apprenti"}:
        if _BAC3_ACCEPTE_PATTERNS.search(full_text):
            bonus_pts += context.scoring_bonus.get("mentionne_bac3_accepte", 10)
        elif _BAC4_5_EXIGE_PATTERNS.search(full_text):
            bonus_pts += context.scoring_malus.get("exige_bac4_ou_plus", -25)

    for neg_kw in context.mots_cles_negatifs:
        if _keyword_in_text(neg_kw, full_norm):
            bonus_pts -= 20

    for excl in context.exclure_entreprises:
        excl_norm = normalize(excl)
        if excl_norm and excl_norm in company_norm:
            bonus_pts -= 100
            break

    score += bonus_pts
    breakdown["bonus_malus"] = bonus_pts

    final = max(0, min(score, 100))
    breakdown["total"] = final
    return final, breakdown


def calculate_score(offre: JobOffer, cv_data: CVData, context: SearchContext) -> int:
    """Calcule un score de pertinence (0–100) pour une offre."""
    final, _ = explain_score(offre, cv_data, context)
    logger.debug(
        "[%s] Stack=%s → Score=%d",
        offre.titre[:40], offre.stack_detectee, final,
    )
    return final


def score_offers(
    offers: list[JobOffer], cv_data: CVData, context: SearchContext
) -> list[JobOffer]:
    """Score toutes les offres et filtre par score_minimum."""
    for offre in offers:
        offre.score = calculate_score(offre, cv_data, context)

    scored = [o for o in offers if o.score >= context.score_minimum]
    scored.sort(key=lambda o: o.score, reverse=True)

    logger.info(
        "Scoring terminé : %d/%d offres au-dessus du seuil (%d%%)",
        len(scored), len(offers), context.score_minimum,
    )
    return scored
