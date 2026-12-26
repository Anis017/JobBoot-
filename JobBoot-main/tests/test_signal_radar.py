"""Tests for Signal Radar (instant alerts) and Ghost-Job risk scoring."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from app.models import CandidateProfile, JobOfferRecord, User
from app.routers.deps import compute_ghost_risk
from app.schemas import ProfileUpdateRequest
from app.services.alert_service import send_instant_job_alerts


def test_compute_ghost_risk_levels():
    now = datetime.now(timezone.utc)

    fresh_job = JobOfferRecord(
        user_id=1,
        offer_hash="h1",
        titre="Dev",
        date_publication=(now - timedelta(days=2)).strftime("%Y-%m-%d"),
        is_closed=False,
    )
    assert compute_ghost_risk(fresh_job)["level"] == "fresh"

    aging_job = JobOfferRecord(
        user_id=1,
        offer_hash="h2",
        titre="Dev",
        date_publication=(now - timedelta(days=18)).strftime("%Y-%m-%d"),
        is_closed=False,
    )
    assert compute_ghost_risk(aging_job)["level"] == "aging"

    ghost_job = JobOfferRecord(
        user_id=1,
        offer_hash="h3",
        titre="Dev",
        date_publication=(now - timedelta(days=42)).strftime("%Y-%m-%d"),
        is_closed=False,
    )
    assert compute_ghost_risk(ghost_job)["level"] == "ghost"

    closed_job = JobOfferRecord(
        user_id=1,
        offer_hash="h4",
        titre="Dev",
        date_publication="2026-01-01",
        is_closed=True,
    )
    assert compute_ghost_risk(closed_job)["level"] == "closed"


def test_profile_webhook_validation():
    with pytest.raises(ValidationError):
        ProfileUpdateRequest(alert_webhook_url="http://insecure.example.com/hook")

    ok = ProfileUpdateRequest(alert_webhook_url="https://discord.com/api/webhooks/123/abc")
    assert ok.alert_webhook_url == "https://discord.com/api/webhooks/123/abc"


def test_send_instant_job_alerts_filters_by_score():
    user = User(id=1, email="a@b.fr", password_hash="x", extension_api_key="k", preferred_lang="fr")
    profile = CandidateProfile(
        user_id=1,
        instant_alerts_enabled=True,
        alert_min_score=85,
        alert_webhook_url="https://discord.com/api/webhooks/123/abc",
    )
    low_job = JobOfferRecord(user_id=1, offer_hash="l", titre="Low", score=70, is_closed=False)
    high_job = JobOfferRecord(user_id=1, offer_hash="h", titre="High", entreprise="Alan", score=92, source="WTTJ", is_closed=False)

    with patch("app.services.alert_service.send_webhook_alert", return_value=True) as mock_hook:
        res = send_instant_job_alerts(user, profile, [low_job, high_job])
        assert res["webhook"] is True
        mock_hook.assert_called_once()
        sent_jobs = mock_hook.call_args[0][2]
        assert len(sent_jobs) == 1
        assert sent_jobs[0].titre == "High"
