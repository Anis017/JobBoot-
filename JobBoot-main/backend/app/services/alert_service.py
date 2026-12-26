"""Instant job signal alerts (Discord, Slack, generic webhook, and Telegram)."""

from __future__ import annotations

import logging
import os
from typing import Any, Sequence

import httpx

from app.models import CandidateProfile, JobOfferRecord, User

logger = logging.getLogger("jobboot.alerts")


def _format_alert_lines(jobs: Sequence[JobOfferRecord], lang: str = "fr") -> str:
    header = (
        "⚡ **JobBoot Signal Radar — Nouvelles offres à fort match :**"
        if lang == "fr"
        else "⚡ **JobBoot Signal Radar — High-match jobs just dropped:**"
    )
    lines = [header]
    for job in jobs[:5]:
        url = job.url or job.apply_url or ""
        company = job.entreprise or ("Entreprise" if lang == "fr" else "Company")
        link_part = f" — {url}" if url else ""
        lines.append(f"• **[{job.score}%]** {job.titre} ({company} · {job.source}){link_part}")
    return "\n".join(lines)


def send_webhook_alert(webhook_url: str, message: str, jobs: Sequence[JobOfferRecord] | None = None) -> bool:
    """Envoie une alerte vers Discord, Slack ou un webhook JSON générique."""
    url = (webhook_url or "").strip()
    if not url.startswith("https://"):
        return False

    payload: dict[str, Any]
    if "discord.com/api/webhooks" in url or "discordapp.com/api/webhooks" in url:
        embeds = []
        for job in (jobs or [])[:5]:
            embeds.append(
                {
                    "title": f"[{job.score}%] {job.titre}",
                    "description": f"{job.entreprise or '—'} · {job.localisation or 'Remote'} · {job.source}",
                    "url": job.url or job.apply_url or None,
                    "color": 0x0071E3 if job.score >= 85 else 0x10B981,
                }
            )
        payload = {"content": message.splitlines()[0], "embeds": embeds} if embeds else {"content": message}
    else:
        payload = {"text": message, "content": message}

    try:
        resp = httpx.post(url, json=payload, timeout=5.0)
        return 200 <= resp.status_code < 300
    except Exception as exc:
        logger.warning("Webhook alert failed: %s", exc)
        return False


def send_telegram_alert(chat_id: str, message: str) -> bool:
    """Envoie une alerte Telegram si TELEGRAM_BOT_TOKEN est configuré."""
    token = (os.getenv("TELEGRAM_BOT_TOKEN") or "").strip()
    cid = (chat_id or "").strip()
    if not token or not cid:
        return False
    try:
        resp = httpx.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": cid, "text": message.replace("**", ""), "disable_web_page_preview": True},
            timeout=5.0,
        )
        return 200 <= resp.status_code < 300
    except Exception as exc:
        logger.warning("Telegram alert failed: %s", exc)
        return False


def send_instant_job_alerts(
    user: User,
    profile: CandidateProfile,
    jobs: Sequence[JobOfferRecord],
) -> dict[str, bool]:
    """Filtre les offres éligibles et notifie les canaux configurés."""
    if not getattr(profile, "instant_alerts_enabled", True):
        return {"webhook": False, "telegram": False}

    min_score = int(getattr(profile, "alert_min_score", 80) or 80)
    eligible = [j for j in jobs if not j.is_closed and int(j.score or 0) >= min_score]
    if not eligible:
        return {"webhook": False, "telegram": False}

    lang = getattr(user, "preferred_lang", "fr") or "fr"
    message = _format_alert_lines(eligible, lang=lang)

    webhook_ok = False
    telegram_ok = False
    webhook_url = getattr(profile, "alert_webhook_url", "") or ""
    if webhook_url:
        webhook_ok = send_webhook_alert(webhook_url, message, eligible)

    chat_id = getattr(profile, "telegram_chat_id", "") or ""
    if chat_id:
        telegram_ok = send_telegram_alert(chat_id, message)

    return {"webhook": webhook_ok, "telegram": telegram_ok}
