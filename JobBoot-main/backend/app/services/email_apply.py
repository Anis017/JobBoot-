"""
Envoi de candidatures par email (SMTP) avec CV PDF en pièce jointe et mode Dry-Run.
"""

import smtplib
from email.message import EmailMessage
from typing import Any

from app.models import CandidateProfile, User
from app.services.storage_service import read_cv_bytes
from app.settings import get_settings


def send_application_email(
    user: User,
    profile: CandidateProfile,
    to_email: str,
    subject: str,
    body: str,
    dry_run_override: bool | None = None,
) -> dict[str, Any]:
    """
    Envoie une candidature directe par email avec le CV du candidat en pièce jointe.
    Retourne un rapport structuré (sent | dry_run).
    """
    settings = get_settings()
    is_dry_run = (
        settings.email_apply_dry_run
        if dry_run_override is None
        else dry_run_override
    )
    if not settings.smtp_host or not settings.smtp_user:
        is_dry_run = True

    attachment_name = profile.cv_filename if profile.cv_path else ""

    if is_dry_run:
        return {
            "status": "dry_run",
            "to": to_email,
            "subject": subject,
            "attachment": attachment_name or None,
            "message": "Dry-run mode active (configure SMTP_* and EMAIL_APPLY_DRY_RUN=false to send real emails).",
        }

    msg = EmailMessage()
    sender = settings.smtp_from or settings.smtp_user
    msg["From"] = f"{user.full_name} <{sender}>" if user.full_name else sender
    msg["Reply-To"] = user.email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    if attachment_name:
        cv_bytes = read_cv_bytes(profile.cv_path)
        if cv_bytes:
            msg.add_attachment(
                cv_bytes,
                maintype="application",
                subtype="pdf",
                filename=attachment_name,
            )

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)

    return {
        "status": "sent",
        "to": to_email,
        "subject": subject,
        "attachment": attachment_name or None,
        "message": "Email sent successfully.",
    }


def send_simple_email(to_email: str, subject: str, body: str) -> dict[str, Any]:
    """Envoi texte simple (respecte le dry-run / l'absence de SMTP, comme les autres emails)."""
    settings = get_settings()
    if settings.email_apply_dry_run or not settings.smtp_host or not settings.smtp_user:
        return {
            "status": "dry_run",
            "to": to_email,
            "subject": subject,
            "message": "Dry-run: email not sent (configure SMTP_* and EMAIL_APPLY_DRY_RUN=false).",
        }
    msg = EmailMessage()
    sender = settings.smtp_from or settings.smtp_user
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)
    return {"status": "sent", "to": to_email, "subject": subject, "message": "Email sent successfully."}


def send_verification_email(user: User, raw_token: str) -> dict[str, Any]:
    """Email de confirmation d'adresse (lien /verify-email, 24 h, usage unique)."""
    settings = get_settings()
    verify_url = f"{settings.frontend_url}/verify-email?token={raw_token}"
    return send_simple_email(
        user.email,
        "JobBoot — Confirmez votre adresse email",
        "Bonjour,\n\n"
        "Confirmez votre adresse email JobBoot en cliquant sur ce lien (valide 24 heures) :\n"
        f"{verify_url}\n\n"
        "Si vous n'êtes pas à l'origine de cette inscription, ignorez cet email.\n",
    )


def send_new_jobs_digest(user: User, jobs: list[Any]) -> dict[str, Any]:
    """Digest quotidien des nouvelles offres matchees (top scores)."""
    settings = get_settings()
    lines = [
        f"Bonjour {user.full_name or ''},".rstrip(),
        "",
        f"{len(jobs)} nouvelle(s) offre(s) correspondent a votre profil :",
        "",
    ]
    for job in jobs[:10]:
        titre = getattr(job, "titre", "") or ""
        entreprise = getattr(job, "entreprise", "") or ""
        score = getattr(job, "score", "")
        url = getattr(job, "url", "") or ""
        lines.append(f"- {titre} — {entreprise} (score {score})")
        if url:
            lines.append(f"  {url}")
    lines += [
        "",
        f"Voir toutes vos offres : {settings.frontend_url}/dashboard",
        "",
        "Vous recevez ce digest quotidien. Desactivez-le dans Profil & CV > digest quotidien.",
    ]
    return send_simple_email(
        user.email,
        f"JobBoot — {len(jobs)} nouvelle(s) offre(s) pour vous",
        "\n".join(lines),
    )


def send_payment_failed_email(user: User) -> dict[str, Any]:
    """Alerte dunning : paiement Stripe echoue, compte passe en past_due."""
    settings = get_settings()
    return send_simple_email(
        user.email,
        "JobBoot — Paiement echoue, action requise",
        "Bonjour,\n\n"
        "Votre dernier paiement JobBoot a echoue et votre abonnement est passe en periode de grace.\n"
        "Mettez a jour votre moyen de paiement pour conserver vos fonctionnalites Pro/Turbo :\n"
        f"{settings.frontend_url}/dashboard?tab=billing\n\n"
        "Sans regularisation, l'abonnement sera annule par Stripe.\n",
    )


def send_password_reset_email(user: User, raw_token: str) -> dict[str, Any]:
    """Envoie le lien de réinitialisation (respecte EMAIL_APPLY_DRY_RUN / absence de SMTP)."""
    settings = get_settings()
    reset_url = f"{settings.frontend_url}/reset-password?token={raw_token}"
    if settings.email_apply_dry_run or not settings.smtp_host or not settings.smtp_user:
        return {
            "status": "dry_run",
            "to": user.email,
            "message": "Dry-run: reset email not sent (configure SMTP_* and EMAIL_APPLY_DRY_RUN=false).",
        }

    msg = EmailMessage()
    sender = settings.smtp_from or settings.smtp_user
    msg["From"] = sender
    msg["To"] = user.email
    msg["Subject"] = "JobBoot — Réinitialisation de votre mot de passe"
    msg.set_content(
        "Bonjour,\n\n"
        "Vous avez demandé la réinitialisation de votre mot de passe JobBoot.\n"
        f"Utilisez ce lien (valide 1 heure, usage unique) : {reset_url}\n\n"
        "Si vous n'êtes pas à l'origine de cette demande, ignorez cet email.\n"
    )

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        smtp.starttls()
        smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)

    return {"status": "sent", "to": user.email, "message": "Reset email sent successfully."}
