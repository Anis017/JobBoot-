"""Routes de facturation et webhooks Stripe."""

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.routers.deps import serialize_user
from app.schemas import CheckoutRequest
from app.security import get_current_user
from app.services.billing_service import (
    create_checkout_session,
    create_portal_session,
    process_stripe_webhook,
)
from app.settings import PLAN_CONFIGS, get_settings

router = APIRouter(prefix="/api/billing", tags=["billing"])


@router.get("/plans")
def get_plans(response: Response) -> dict[str, Any]:
    response.headers["Cache-Control"] = "public, max-age=300"
    return {"plans": PLAN_CONFIGS}


@router.post("/checkout")
def checkout(
    payload: CheckoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return create_checkout_session(db, user, payload.plan, payload.billing_cycle)


@router.post("/portal")
def billing_portal(user: User = Depends(get_current_user)) -> dict[str, Any]:
    return create_portal_session(user)


@router.post("/dev-activate")
def dev_activate_plan(
    payload: CheckoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Simulation d'activation d'abonnement uniquement hors production et sans Stripe live."""
    settings = get_settings()
    if settings.environment == "production" or settings.stripe_secret_key:
        raise HTTPException(status_code=403, detail="Dev activation disabled when Stripe/production is active")
    if not user.is_owner:
        user.plan = payload.plan
        user.subscription_status = "active"
        db.commit()
        db.refresh(user)
    return serialize_user(db, user)


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    stripe_signature: str | None = Header(default=None, alias="Stripe-Signature"),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    body = await request.body()
    return process_stripe_webhook(db, body, stripe_signature)
