"""
Gestion Stripe Subscriptions, Customer Portal, Webhooks et contournement gratuit Owner.
"""

from typing import Any

import stripe
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User
from app.settings import PLAN_CONFIGS, get_settings
def _price_id_for_plan(plan: str, billing_cycle: str = "monthly") -> str:
    settings = get_settings()
    if billing_cycle == "annual":
        if plan == "pro":
            return settings.stripe_price_pro_annual
        if plan == "turbo":
            return settings.stripe_price_turbo_annual
        return ""
    if plan == "pro":
        return settings.stripe_price_pro
    if plan == "turbo":
        return settings.stripe_price_turbo
    return ""


def _plan_for_price_id(price_id: str) -> str:
    settings = get_settings()
    if price_id and price_id in {settings.stripe_price_turbo, settings.stripe_price_turbo_annual}:
        return "turbo"
    if price_id and price_id in {settings.stripe_price_pro, settings.stripe_price_pro_annual}:
        return "pro"
    return "pro"


def create_checkout_session(
    db: Session,
    user: User,
    target_plan: str,
    billing_cycle: str = "monthly",
) -> dict[str, Any]:
    if user.is_owner:
        return {
            "mode": "owner_bypass",
            "url": f"{get_settings().frontend_url}/dashboard?billing=owner-free",
            "message": "Owner account has all paid features unlocked permanently for free.",
        }

    if target_plan not in {"pro", "turbo"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Plan must be 'pro' or 'turbo'",
        )

    if billing_cycle not in {"monthly", "annual"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="billing_cycle must be 'monthly' or 'annual'",
        )

    settings = get_settings()
    price_id = _price_id_for_plan(target_plan, billing_cycle)

    if not settings.stripe_secret_key or not price_id:
        if settings.environment == "production":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Stripe {billing_cycle} billing is not configured for {target_plan}",
            )
        return {
            "mode": "dev_test",
            "plan": target_plan,
            "billing_cycle": billing_cycle,
            "url": f"{settings.frontend_url}/dashboard?billing=dev-checkout&plan={target_plan}&cycle={billing_cycle}",
            "message": "Stripe keys not configured — use dev checkout simulation endpoint.",
        }

    stripe.api_key = settings.stripe_secret_key
    if not user.stripe_customer_id:
        customer = stripe.Customer.create(
            email=user.email,
            name=user.full_name or user.email,
            metadata={"user_id": str(user.id)},
        )
        user.stripe_customer_id = customer.id
        db.commit()

    session = stripe.checkout.Session.create(
        customer=user.stripe_customer_id,
        mode="subscription",
        line_items=[{"price": price_id, "quantity": 1}],
        success_url=f"{settings.frontend_url}/dashboard?billing=success&plan={target_plan}&cycle={billing_cycle}",
        cancel_url=f"{settings.frontend_url}/dashboard?billing=canceled",
        metadata={"user_id": str(user.id), "target_plan": target_plan, "billing_cycle": billing_cycle},
    )
    return {"mode": "stripe", "url": session.url, "session_id": session.id}


def create_portal_session(user: User) -> dict[str, Any]:
    settings = get_settings()
    if user.is_owner:
        return {
            "mode": "owner_bypass",
            "url": f"{settings.frontend_url}/dashboard?billing=owner-free",
        }
    if not settings.stripe_secret_key or not user.stripe_customer_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active Stripe billing profile found",
        )
    stripe.api_key = settings.stripe_secret_key
    portal = stripe.billing_portal.Session.create(
        customer=user.stripe_customer_id,
        return_url=f"{settings.frontend_url}/dashboard",
    )
    return {"mode": "stripe", "url": portal.url}


def process_stripe_webhook(db: Session, payload: bytes, sig_header: str | None) -> dict[str, str]:
    settings = get_settings()
    if not settings.stripe_secret_key or not settings.stripe_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Stripe webhook secret not configured",
        )

    stripe.api_key = settings.stripe_secret_key
    try:
        event = stripe.Webhook.construct_event(
            payload=payload,
            sig_header=sig_header,
            secret=settings.stripe_webhook_secret,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid Stripe webhook signature: {exc}",
        ) from exc

    evt_type = event["type"]
    raw_obj = event["data"]["object"]
    data_obj = raw_obj.to_dict() if hasattr(raw_obj, "to_dict") else dict(raw_obj)

    if evt_type == "checkout.session.completed":
        meta = data_obj.get("metadata") or {}
        user_id = meta.get("user_id")
        target_plan = meta.get("target_plan") or "pro"
        user = db.get(User, int(user_id)) if user_id else None
        if not user and data_obj.get("customer"):
            user = db.scalar(select(User).where(User.stripe_customer_id == data_obj["customer"]))
        if user and not user.is_owner:
            user.plan = target_plan if target_plan in PLAN_CONFIGS else "pro"
            user.subscription_status = "active"
            user.stripe_customer_id = data_obj.get("customer") or user.stripe_customer_id
            user.stripe_subscription_id = data_obj.get("subscription") or user.stripe_subscription_id
            db.commit()

    elif evt_type in {"customer.subscription.updated", "customer.subscription.deleted"}:
        customer_id = data_obj.get("customer")
        user = db.scalar(select(User).where(User.stripe_customer_id == customer_id)) if customer_id else None
        if user and not user.is_owner:
            sub_status = data_obj.get("status", "canceled")
            if evt_type == "customer.subscription.deleted" or sub_status in {"canceled", "unpaid"}:
                user.plan = "free"
                user.subscription_status = "canceled"
            else:
                items = (data_obj.get("items") or {}).get("data") or []
                price_id = items[0].get("price", {}).get("id", "") if items else ""
                user.plan = _plan_for_price_id(price_id)
                user.subscription_status = sub_status
            db.commit()

    elif evt_type == "invoice.payment_failed":
        customer_id = data_obj.get("customer")
        user = db.scalar(select(User).where(User.stripe_customer_id == customer_id)) if customer_id else None
        if user and not user.is_owner:
            was_past_due = user.subscription_status == "past_due"
            user.subscription_status = "past_due"
            db.commit()
            if not was_past_due:
                # Dunning : un seul email par bascule en past_due (pas a chaque retry Stripe).
                try:
                    from app.services.email_apply import send_payment_failed_email

                    send_payment_failed_email(user)
                except Exception:
                    pass

    elif evt_type == "invoice.paid":
        customer_id = data_obj.get("customer")
        user = db.scalar(select(User).where(User.stripe_customer_id == customer_id)) if customer_id else None
        if user and not user.is_owner and user.subscription_status == "past_due":
            user.subscription_status = "active"
            db.commit()

    return {"status": "ok", "event": evt_type}
