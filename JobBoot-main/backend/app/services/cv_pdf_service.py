"""Générateur de CV PDF ATS-friendly adapté dynamiquement à chaque offre d'emploi."""

import html
import io
import re
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from app.models import CandidateProfile, JobOfferRecord, User


def _esc(text: str) -> str:
    return html.escape((text or "").strip())


def _prioritize_skills(
    stack: list[str],
    job_title: str,
    description: str,
) -> list[str]:
    """Place les compétences mentionnées dans l'offre en tête de liste."""
    haystack = f"{job_title} {description}".lower()
    matched: list[str] = []
    other: list[str] = []
    seen: set[str] = set()
    for skill in stack:
        s = skill.strip()
        if not s or s.lower() in seen:
            continue
        seen.add(s.lower())
        if re.search(r"(?<![a-z0-9])" + re.escape(s.lower()) + r"(?![a-z0-9])", haystack):
            matched.append(s)
        else:
            other.append(s)
    return matched + other


def build_tailored_cv_pdf(
    user: User,
    profile: CandidateProfile,
    job: JobOfferRecord,
    tailored: dict[str, Any],
    lang: str = "fr",
) -> bytes:
    """Construit un CV PDF mono-colonne lisible par les ATS, adapté à l'offre."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"CV - {user.full_name or user.email} - {job.titre}",
    )

    styles = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "JBName",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#1d1d1f"),
        spaceAfter=2,
    )
    meta_style = ParagraphStyle(
        "JBMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#6e6e73"),
        spaceAfter=6,
    )
    headline_style = ParagraphStyle(
        "JBHeadline",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=15,
        textColor=colors.HexColor("#0071e3"),
        spaceAfter=8,
    )
    section_style = ParagraphStyle(
        "JBSection",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#1d1d1f"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "JBBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1d1d1f"),
        spaceAfter=3,
    )

    story: list[Any] = []

    # 1. Header
    full_name = user.full_name or user.email.split("@")[0]
    story.append(Paragraph(_esc(full_name), name_style))

    contact_parts = [p for p in [user.email, profile.phone, profile.location, profile.linkedin_url] if p]
    if contact_parts:
        story.append(Paragraph(_esc("  |  ".join(contact_parts)), meta_style))

    story.append(Paragraph(_esc(job.titre), headline_style))
    story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#d2d2d7")))
    story.append(Spacer(1, 6))

    # 2. Summary tailored to the role
    summary_title = "PROFIL" if lang == "fr" else "SUMMARY"
    story.append(Paragraph(summary_title, section_style))
    summary_text = tailored.get("match_summary") or (
        f"{profile.education_level} — {profile.level}"
    )
    story.append(Paragraph(_esc(summary_text), body_style))

    # 3. Tailored Highlights
    highlights = tailored.get("cv_highlights") or tailored.get("key_selling_points") or []
    if highlights:
        hl_title = "POINTS FORTS POUR CE POSTE" if lang == "fr" else "RELEVANT HIGHLIGHTS"
        story.append(Paragraph(hl_title, section_style))
        for item in highlights[:5]:
            story.append(Paragraph(f"•  {_esc(str(item))}", body_style))

    # 4. Prioritized Skills
    raw_stack = list(dict.fromkeys((profile.cv_stack or []) + (profile.positive_keywords or [])))
    ordered_skills = _prioritize_skills(raw_stack, job.titre, job.description)[:18]
    if ordered_skills:
        skills_title = "COMPÉTENCES CLÉS" if lang == "fr" else "KEY SKILLS"
        story.append(Paragraph(skills_title, section_style))
        story.append(Paragraph(_esc(" · ".join(ordered_skills)), body_style))

    # 5. Education & Availability
    edu_title = "FORMATION & DISPONIBILITÉ" if lang == "fr" else "EDUCATION & AVAILABILITY"
    story.append(Paragraph(edu_title, section_style))
    edu_parts = [p for p in [profile.education_level, profile.school] if p]
    if edu_parts:
        story.append(Paragraph(_esc(" — ".join(edu_parts)), body_style))
    avail_parts = [
        p
        for p in [
            ", ".join(profile.contract_types or []),
            profile.contract_duration,
            profile.study_rhythm,
            f"Dispo: {profile.availability_date}" if profile.availability_date else "",
        ]
        if p
    ]
    if avail_parts:
        story.append(Paragraph(_esc(" | ".join(avail_parts)), body_style))

    # 6. Original CV Details (preserved truthfully)
    if (profile.cv_text or "").strip():
        exp_title = "PARCOURS & EXPÉRIENCES" if lang == "fr" else "EXPERIENCE & BACKGROUND"
        story.append(Paragraph(exp_title, section_style))
        for line in (profile.cv_text or "").splitlines():
            clean = line.strip()
            if clean:
                story.append(Paragraph(_esc(clean[:320]), body_style))

    doc.build(story)
    return buf.getvalue()
