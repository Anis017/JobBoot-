"""Routes d'administration réservées au compte Fondateur (Owner)."""

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApplicationRecord, AuditEvent, JobOfferRecord, User
from app.routers.deps import client_ip, serialize_user
from app.schemas import AdminPlanUpdateRequest
from app.security import effective_plan, record_audit, require_owner
from app.settings import PLAN_CONFIGS

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/overview")
def admin_overview(
    user_limit: int = Query(default=500, ge=1, le=5000),
    _owner: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    total_users = int(db.scalar(select(func.count(User.id))) or 0)
    total_jobs = int(db.scalar(select(func.count(JobOfferRecord.id))) or 0)
    total_apps = int(db.scalar(select(func.count(ApplicationRecord.id))) or 0)
    price_case = case(
        (User.plan == "pro", int(PLAN_CONFIGS["pro"]["price_eur"])),
        (User.plan == "turbo", int(PLAN_CONFIGS["turbo"]["price_eur"])),
        else_=0,
    )
    est_mrr = int(
        db.scalar(select(func.coalesce(func.sum(price_case), 0)).where(User.is_owner.is_(False))) or 0
    )
    plan_rows = db.execute(
        select(
            case(
                (User.is_owner.is_(True), "owner"),
                (User.plan.in_(["free", "pro", "turbo"]), User.plan),
                else_="free",
            ),
            func.count(User.id),
        ).group_by(
            case(
                (User.is_owner.is_(True), "owner"),
                (User.plan.in_(["free", "pro", "turbo"]), User.plan),
                else_="free",
            )
        )
    ).all()
    plan_counts = {str(plan): int(count) for plan, count in plan_rows}

    users = (
        db.scalars(select(User).order_by(User.created_at.desc()).limit(user_limit)).all()
    )

    return {
        "total_users": total_users,
        "total_jobs_tracked": total_jobs,
        "total_applications": total_apps,
        "estimated_mrr_eur": est_mrr,
        "plan_breakdown": plan_counts,
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "is_owner": u.is_owner,
                "plan": effective_plan(u),
                "subscription_status": u.subscription_status,
                "created_at": u.created_at.isoformat(),
            }
            for u in users
        ],
    }


@router.get("/analytics")
def admin_analytics(_owner: User = Depends(require_owner), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Analytics first-party (aucun tracker tiers) : inscriptions + événements produit 30 j."""
    now = datetime.now(timezone.utc)
    since_7d = now - timedelta(days=7)
    since_30d = now - timedelta(days=30)
    signups_total = int(db.scalar(select(func.count(User.id))) or 0)
    signups_7d = int(db.scalar(select(func.count(User.id)).where(User.created_at >= since_7d)) or 0)
    signups_30d = int(db.scalar(select(func.count(User.id)).where(User.created_at >= since_30d)) or 0)
    verified = int(db.scalar(select(func.count(User.id)).where(User.email_verified.is_(True))) or 0)
    mfa_users = int(db.scalar(select(func.count(User.id)).where(User.mfa_enabled.is_(True))) or 0)
    event_rows = db.execute(
        select(AuditEvent.event_type, func.count(AuditEvent.id))
        .where(AuditEvent.created_at >= since_30d)
        .group_by(AuditEvent.event_type)
    ).all()
    events_30d = {str(evt): int(count) for evt, count in event_rows}
    return {
        "signups": {"total": signups_total, "last_7d": signups_7d, "last_30d": signups_30d},
        "email_verified_users": verified,
        "mfa_users": mfa_users,
        "events_30d": events_30d,
        "activation_30d": {
            "scrape_started": events_30d.get("scrape_started", 0),
            "tailor_generated": events_30d.get("tailor_generated", 0),
            "application_created": events_30d.get("application_created", 0),
        },
    }


@router.patch("/users/{target_user_id}/plan")
def admin_update_user_plan(
    target_user_id: int,
    payload: AdminPlanUpdateRequest,
    request: Request,
    _owner: User = Depends(require_owner),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    target = db.get(User, target_user_id)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target.plan = payload.plan
    if payload.is_owner is not None:
        target.is_owner = payload.is_owner
    if target.is_owner:
        target.plan = "owner"
        target.subscription_status = "owner_free"
    db.commit()
    db.refresh(target)
    record_audit(db, target.id, "admin_plan_changed", client_ip(request), detail=f"plan={target.plan}")
    return serialize_user(db, target)
