"""
Service IA multi-fournisseurs (Gemini Interactions API par défaut + OpenAI compatible + fallback déterministe).
Génère des lettres de motivation ciblées et répond aux questions de formulaires ATS.
"""

import json
import logging
import re
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.models import CandidateProfile, JobOfferRecord, User
from app.settings import get_settings

logger = logging.getLogger("jobboot.ai")


class TailoredApplicationOutput(BaseModel):
    cover_letter: str = Field(description="Lettre ou message de motivation concis et personnalisé.")
    email_subject: str = Field(description="Objet d'email accrocheur pour candidature directe.")
    match_summary: str = Field(
        default="",
        description="Résumé concis (1-2 phrases) expliquant l'adéquation entre le profil et l'offre.",
    )
    key_selling_points: list[str] = Field(description="3 points forts alignés entre le CV et l'offre.")
    missing_keywords: list[str] = Field(
        default_factory=list,
        description="3 à 5 mots-clés ou compétences de l'offre absents ou peu visibles dans le CV.",
    )
    cv_highlights: list[str] = Field(
        default_factory=list,
        description="3 puces de CV reformulées pour mettre en avant l'expérience pertinente sans rien inventer.",
    )
    interview_questions: list[str] = Field(
        default_factory=list,
        description="3 questions d'entretien probables pour ce poste et cette entreprise.",
    )
    screening_answers: dict[str, str] = Field(
        default_factory=dict,
        description="Réponses proposées pour chaque question ATS fournie.",
    )


_COMMON_SKILLS = [
    "python", "typescript", "javascript", "react", "next.js", "node.js", "fastapi",
    "django", "flask", "sql", "postgresql", "mongodb", "redis", "docker", "kubernetes",
    "aws", "gcp", "azure", "terraform", "ci/cd", "git", "linux", "java", "c++", "c#",
    "go", "rust", "graphql", "rest", "api", "agile", "scrum", "jira", "figma",
    "excel", "power bi", "tableau", "pandas", "numpy", "pytorch", "tensorflow",
    "llm", "gemini", "openai", "nlp", "data", "devops", "sécurité", "security",
    "cloud", "microservices", "tailwind", "html", "css", "php", "symfony", "laravel",
]


def _extract_skill_tokens(text: str) -> list[str]:
    lowered = (text or "").lower()
    found: list[str] = []
    for skill in _COMMON_SKILLS:
        pattern = r"(?<![a-z0-9])" + re.escape(skill) + r"(?![a-z0-9])"
        if re.search(pattern, lowered):
            found.append(skill)
    return found


def quick_match_check(cv_text: str, job_description: str, lang: str = "fr") -> dict[str, Any]:
    """Analyse rapide publique (sans inscription) entre un CV et une offre."""
    cv_tokens = set(_extract_skill_tokens(cv_text))
    job_tokens = _extract_skill_tokens(job_description)

    matched = [t for t in job_tokens if t in cv_tokens]
    missing = [t for t in job_tokens if t not in cv_tokens]

    if job_tokens:
        ratio = len(matched) / len(job_tokens)
        score = max(25, min(98, round(30 + ratio * 68)))
    else:
        # Fallback lexical overlap when few known tech tokens are present
        cv_words = {w for w in re.findall(r"[a-zà-ÿ]{4,}", (cv_text or "").lower())}
        job_words = {w for w in re.findall(r"[a-zà-ÿ]{4,}", (job_description or "").lower())}
        overlap = len(cv_words & job_words)
        score = max(35, min(92, 40 + overlap * 3))

    if lang == "en":
        summary = (
            f"Strong alignment ({score}%): {len(matched)} key skills matched."
            if score >= 70
            else f"Moderate alignment ({score}%): add missing keywords to pass ATS filters."
        )
        tips = [
            f"Highlight {', '.join(matched[:3])} in your top summary." if matched else "Mirror the exact job title in your CV headline.",
            f"Address missing skills if you have them: {', '.join(missing[:4])}." if missing else "Your core stack aligns well with the requirements.",
            "Quantify 2–3 achievements with metrics (latency, revenue, users, time saved).",
        ]
    else:
        summary = (
            f"Forte adéquation ({score}%) : {len(matched)} compétences clés détectées."
            if score >= 70
            else f"Adéquation modérée ({score}%) : intégrez les mots-clés manquants pour passer les filtres ATS."
        )
        tips = [
            f"Mettez en avant {', '.join(matched[:3])} dès l'accroche de votre CV." if matched else "Reprenez l'intitulé exact du poste dans le titre de votre CV.",
            f"Ajoutez les mots-clés manquants si vous les maîtrisez : {', '.join(missing[:4])}." if missing else "Votre stack technique couvre bien les attentes de l'offre.",
            "Chiffrez 2 à 3 réalisations concrètes (impact, délais gagnés, volume traité).",
        ]

    return {
        "score": score,
        "summary": summary,
        "matched_keywords": matched[:8],
        "missing_keywords": missing[:6],
        "tips": tips,
    }


def _build_candidate_snapshot(user: User, profile: CandidateProfile) -> dict[str, Any]:
    return {
        "full_name": user.full_name or "Candidat",
        "email": user.email,
        "phone": profile.phone,
        "location": profile.location,
        "school": profile.school,
        "education_level": profile.education_level,
        "level": profile.level,
        "contract_types": profile.contract_types,
        "study_rhythm": profile.study_rhythm,
        "availability_date": profile.availability_date,
        "contract_duration": profile.contract_duration,
        "work_authorization": profile.work_authorization,
        "stack": list(dict.fromkeys((profile.cv_stack or []) + (profile.positive_keywords or [])))[:20],
        "cv_excerpt": (profile.cv_text or "")[:1800],
        "custom_qa": profile.custom_qa or {},
    }


def _fallback_template(
    user: User,
    profile: CandidateProfile,
    job_title: str,
    company: str,
    description: str,
    questions: list[str],
    lang: str,
) -> dict[str, Any]:
    """Génération structurée sans clé API (utile en dev ou si le fournisseur est indisponible)."""
    name = user.full_name or user.email.split("@")[0]
    stack = list(dict.fromkeys((profile.cv_stack or []) + (profile.positive_keywords or [])))[:6]
    stack_str = ", ".join(stack) if stack else "gestion de projet IT, analyse de données et outils numériques"
    contract = ", ".join(profile.contract_types or ["Alternance"])
    school_info = f" ({profile.education_level} — {profile.school})" if profile.school else f" ({profile.education_level})"

    if lang == "en":
        subject = f"Application: {job_title} ({contract}) — {name}"
        letter = (
            f"Dear {company or 'Hiring Team'},\n\n"
            f"I am excited to apply for the {job_title} position at {company or 'your company'}. "
            f"Currently studying {school_info}, I combine academic training with hands-on skills in {stack_str}.\n\n"
            f"Available from {profile.availability_date or 'immediately'} for {profile.contract_duration or '12-24 months'}, "
            f"I am eager to contribute quickly to your team's delivery and operational goals.\n\n"
            f"Thank you for your consideration.\n{name}"
        )
        points = [
            f"Profile aligned with {job_title} ({profile.level})",
            f"Core skills: {stack_str}",
            f"Availability: {profile.availability_date or 'Flexible'} ({profile.study_rhythm or contract})",
        ]
    else:
        subject = f"Candidature {contract} — {job_title} | {name}"
        letter = (
            f"Madame, Monsieur,\n\n"
            f"Actuellement en formation {school_info}, je vous adresse ma candidature pour le poste "
            f"de {job_title} au sein de {company or 'votre entreprise'}.\n\n"
            f"Mon parcours m'a permis de développer des compétences concrètes en {stack_str}, "
            f"directement mobilisables sur vos enjeux opérationnels.\n\n"
            f"Disponible à partir du {profile.availability_date or 'prochainement'} pour une durée de "
            f"{profile.contract_duration or '12 à 24 mois'} ({profile.study_rhythm or contract}), "
            f"je serais ravi d'échanger avec vous lors d'un entretien.\n\n"
            f"Cordialement,\n{name}"
        )
        points = [
            f"Profil {profile.level} ({profile.education_level}) ciblant {job_title}",
            f"Compétences clés : {stack_str}",
            f"Disponibilité : {profile.availability_date or 'Flexible'} — {profile.study_rhythm or contract}",
        ]

    answers: dict[str, str] = {}
    for q in questions:
        ql = q.lower()
        if any(k in ql for k in ("rythme", "rhythm", "schedule")):
            answers[q] = profile.study_rhythm or "3 semaines entreprise / 1 semaine école"
        elif any(k in ql for k in ("disponib", "start", "date")):
            answers[q] = profile.availability_date or "Dès septembre / immédiate"
        elif any(k in ql for k in ("durée", "duration", "mois", "month")):
            answers[q] = profile.contract_duration or "12 à 24 mois"
        elif any(k in ql for k in ("autoris", "visa", "work", "permit", "national")):
            answers[q] = profile.work_authorization or "Oui, autorisé à travailler en France"
        elif any(k in ql for k in ("école", "school", "formation", "dipl", "niveau", "degree")):
            answers[q] = f"{profile.education_level} {profile.school}".strip()
        elif any(k in ql for k in ("linkedin", "profil")):
            answers[q] = profile.linkedin_url or ""
        elif any(k in ql for k in ("motiv", "pourquoi", "why", "présent", "about")):
            answers[q] = letter
        else:
            answers[q] = (profile.custom_qa or {}).get(
                q,
                f"Candidat {profile.education_level} disponible ({profile.contract_duration}) avec maîtrise de {stack_str}.",
            )

    cv_text_full = " ".join(stack) + " " + (profile.cv_text or "")
    cv_tokens = set(_extract_skill_tokens(cv_text_full))
    job_tokens = _extract_skill_tokens(f"{job_title} {description}")
    matched_kw = [t for t in job_tokens if t in cv_tokens][:5]
    missing_kw = [t for t in job_tokens if t not in cv_tokens][:5]

    if lang == "en":
        match_summary = (
            f"Aligned on {', '.join(matched_kw[:3]) or stack_str} for {job_title} at {company or 'this company'}."
        )
        cv_highlights = [
            f"Built and delivered projects using {stack_str} directly applicable to {job_title}.",
            f"Academic foundation ({profile.education_level}{f' at {profile.school}' if profile.school else ''}) paired with hands-on delivery.",
            f"Ready to start {profile.availability_date or 'immediately'} ({profile.study_rhythm or contract}).",
        ]
        interview_questions = [
            f"Why {company or 'our company'} and why this {job_title} role?",
            f"Walk us through a concrete project using {matched_kw[0] if matched_kw else (stack[0] if stack else 'your core stack')}.",
            f"How would you ramp up quickly on {missing_kw[0] if missing_kw else 'our team stack'}?",
        ]
    else:
        match_summary = (
            f"Profil aligné sur {', '.join(matched_kw[:3]) or stack_str} pour le poste de {job_title} chez {company or 'cette entreprise'}."
        )
        cv_highlights = [
            f"Mise en œuvre de projets concrets autour de {stack_str}, directement transférables au poste de {job_title}.",
            f"Formation {profile.education_level}{f' ({profile.school})' if profile.school else ''} orientée résultats et exécution.",
            f"Disponibilité immédiate/planifiée ({profile.availability_date or 'flexible'}) — {profile.study_rhythm or contract}.",
        ]
        interview_questions = [
            f"Pourquoi {company or 'notre entreprise'} et ce poste de {job_title} ?",
            f"Présentez un projet concret réalisé avec {matched_kw[0] if matched_kw else (stack[0] if stack else 'vos outils principaux')}.",
            f"Comment comptez-vous monter rapidement en compétence sur {missing_kw[0] if missing_kw else 'notre environnement technique'} ?",
        ]

    return {
        "provider": "template",
        "cover_letter": letter,
        "email_subject": subject,
        "match_summary": match_summary,
        "key_selling_points": points,
        "missing_keywords": missing_kw,
        "cv_highlights": cv_highlights,
        "interview_questions": interview_questions,
        "screening_answers": answers,
    }


def _call_gemini(prompt: str, system_instruction: str) -> dict[str, Any]:
    from google import genai

    settings = get_settings()
    client = genai.Client(api_key=settings.gemini_api_key)
    interaction = client.interactions.create(
        model=settings.gemini_model,
        system_instruction=system_instruction,
        input=prompt,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": TailoredApplicationOutput.model_json_schema(),
        },
        store=False,
    )
    parsed = TailoredApplicationOutput.model_validate_json(interaction.output_text or "{}")
    data = parsed.model_dump()
    data["provider"] = f"gemini:{settings.gemini_model}"
    return data


def _call_openai(prompt: str, system_instruction: str) -> dict[str, Any]:
    settings = get_settings()
    url = f"{settings.openai_base_url.rstrip('/')}/chat/completions"
    resp = httpx.post(
        url,
        headers={
            "Authorization": f"Bearer {settings.openai_api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": settings.openai_model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.4,
        },
        timeout=35.0,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"]
    parsed = TailoredApplicationOutput.model_validate(json.loads(content))
    data = parsed.model_dump()
    data["provider"] = f"openai:{settings.openai_model}"
    return data


def generate_tailored_application(
    user: User,
    profile: CandidateProfile,
    job_title: str,
    company: str,
    description: str,
    questions: list[str] | None = None,
    lang: str = "fr",
    job_record: JobOfferRecord | None = None,
) -> dict[str, Any]:
    """Génère lettre, objet email, arguments clés et réponses ATS via Gemini/OpenAI/Fallback."""
    settings = get_settings()
    q_list = [q.strip() for q in (questions or []) if q and q.strip()]
    snapshot = _build_candidate_snapshot(user, profile)

    lang_label = "English" if lang == "en" else "French"
    system_instruction = (
        f"You are an expert career coach and ATS application assistant. "
        f"Respond strictly in {lang_label} and strictly as valid JSON matching keys: "
        f"cover_letter, email_subject, match_summary, key_selling_points (3 items), "
        f"missing_keywords (3-5 skills from job missing in CV), cv_highlights (3 tailored CV bullets), "
        f"interview_questions (3 likely interview questions), screening_answers (object mapping each question). "
        f"Never invent fake degrees or work experience; stay faithful to the candidate profile."
    )
    prompt = json.dumps(
        {
            "candidate": snapshot,
            "job": {
                "title": job_title,
                "company": company,
                "description": (description or "")[:2500],
                "source": job_record.source if job_record else "",
                "contract": job_record.type_contrat if job_record else "",
            },
            "screening_questions": q_list,
        },
        ensure_ascii=False,
    )

    provider_pref = settings.ai_provider.lower()
    if provider_pref in {"auto", "gemini"} and settings.gemini_api_key:
        try:
            return _call_gemini(prompt, system_instruction)
        except Exception as exc:
            logger.warning("Gemini fallback triggered (%s)", exc)

    if provider_pref in {"auto", "openai"} and settings.openai_api_key:
        try:
            return _call_openai(prompt, system_instruction)
        except Exception as exc:
            logger.warning("OpenAI fallback triggered (%s)", exc)

    return _fallback_template(user, profile, job_title, company, description, q_list, lang)
