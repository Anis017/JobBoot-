"""Routes de profil candidat et import de CV / context.json."""

import json
import os
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.routers.deps import get_or_create_profile, serialize_profile
from app.schemas import ProfileUpdateRequest
from app.security import get_current_user
from app.services.scraper_service import apply_context_dict_to_profile, parse_uploaded_cv
from app.services.storage_service import delete_cv, save_cv

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    profile = get_or_create_profile(db, user)
    return serialize_profile(user, profile)


@router.put("")
def update_profile(
    payload: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    profile = get_or_create_profile(db, user)
    data = payload.model_dump(exclude_unset=True)

    if "full_name" in data and data["full_name"] is not None:
        user.full_name = data.pop("full_name").strip()
    if "preferred_lang" in data and data["preferred_lang"] is not None:
        user.preferred_lang = data.pop("preferred_lang")

    for field_name, val in data.items():
        if hasattr(profile, field_name):
            setattr(profile, field_name, val)

    db.commit()
    db.refresh(user)
    db.refresh(profile)
    return serialize_profile(user, profile)


@router.post("/cv")
async def upload_cv(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted")

    content = await file.read(8 * 1024 * 1024 + 1)
    if len(content) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="CV PDF exceeds 8 MB limit")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid PDF")

    try:
        cv_data = parse_uploaded_cv(content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Unable to parse PDF: {exc}") from exc

    profile = get_or_create_profile(db, user)
    previous_cv_path = profile.cv_path
    stored_path = save_cv(user.id, file.filename or "cv.pdf", content)

    profile.cv_filename = os.path.basename(file.filename or "cv.pdf")
    profile.cv_path = stored_path
    profile.cv_text = cv_data.texte_brut
    profile.cv_stack = cv_data.stack_technique
    if not user.full_name and cv_data.nom:
        user.full_name = cv_data.nom

    db.commit()
    db.refresh(profile)
    if previous_cv_path and previous_cv_path != stored_path:
        delete_cv(previous_cv_path)
    return {
        "cv_filename": profile.cv_filename,
        "detected_name": cv_data.nom,
        "cv_stack": cv_data.stack_technique,
        "text_length": len(cv_data.texte_brut),
    }


@router.post("/import-context")
async def import_context_json(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    raw_bytes = await file.read(2 * 1024 * 1024 + 1)
    if len(raw_bytes) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="context.json exceeds 2 MB limit")
    try:
        raw = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON file: {exc}") from exc

    profile = get_or_create_profile(db, user)
    apply_context_dict_to_profile(profile, raw)
    db.commit()
    db.refresh(profile)
    return serialize_profile(user, profile)


@router.post("/test-alert")
def test_instant_alert(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Envoie une alerte de test sur le webhook / Telegram configuré."""
    from app.services.alert_service import send_telegram_alert, send_webhook_alert

    profile = get_or_create_profile(db, user)
    webhook_url = (getattr(profile, "alert_webhook_url", "") or "").strip()
    chat_id = (getattr(profile, "telegram_chat_id", "") or "").strip()

    if not webhook_url and not chat_id:
        raise HTTPException(
            status_code=400,
            detail="Configure a Discord/Slack webhook URL or Telegram Chat ID first.",
        )

    lang = getattr(user, "preferred_lang", "fr") or "fr"
    msg = (
        "⚡ **JobBoot Signal Radar** — Alerte de test réussie ! Vos offres à fort match arriveront ici en temps réel."
        if lang == "fr"
        else "⚡ **JobBoot Signal Radar** — Test alert succeeded! Your high-match jobs will arrive here in real time."
    )
    webhook_ok = send_webhook_alert(webhook_url, msg) if webhook_url else False
    telegram_ok = send_telegram_alert(chat_id, msg) if chat_id else False

    if not webhook_ok and not telegram_ok:
        raise HTTPException(status_code=502, detail="Alert delivery failed (check webhook URL or Telegram token).")

    return {"ok": True, "webhook": webhook_ok, "telegram": telegram_ok}
