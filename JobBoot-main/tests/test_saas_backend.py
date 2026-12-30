import hashlib
import hmac
import json
import os
import sys
import time

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(PROJECT_ROOT, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_saas.db"
    upload_dir = tmp_path / "uploads"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("JWT_SECRET", "test-secret-key-for-pytest-only-123456")
    monkeypatch.setenv("OWNER_EMAIL", "owner@jobboot.test")
    monkeypatch.setenv("OWNER_BOOTSTRAP_SECRET", "boot-secret")
    monkeypatch.setenv("AI_PROVIDER", "template")
    monkeypatch.setenv("EMAIL_APPLY_DRY_RUN", "true")
    monkeypatch.setenv("STRIPE_SECRET_KEY", "")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "")

    from app.settings import get_settings
    get_settings.cache_clear()

    import app.database as db_mod
    import app.main as main_mod
    from sqlalchemy.orm import sessionmaker

    engine = db_mod.build_engine(f"sqlite:///{db_file.as_posix()}")
    db_mod.engine = engine
    db_mod.SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db_mod.init_db(engine)

    with TestClient(main_mod.app) as c:
        yield c


def _register(client: TestClient, email: str, password: str = "Password123!", full_name: str = "Test User"):
    r = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "full_name": full_name, "preferred_lang": "fr"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_owner_free_bypass_and_admin_access(client: TestClient):
    owner_auth = _register(client, "owner@jobboot.test", full_name="Anis Owner")
    assert owner_auth["user"]["is_owner"] is True
    assert owner_auth["user"]["plan"] == "owner"
    assert owner_auth["user"]["usage"]["unlimited"] is True

    headers = {"Authorization": f"Bearer {owner_auth['access_token']}"}

    # Add a job directly into DB via extension/admin or scraper helper
    from app.database import SessionLocal
    from app.models import JobOfferRecord

    with SessionLocal() as db:
        job = JobOfferRecord(
            user_id=owner_auth["user"]["id"],
            offer_hash="hash-owner-1",
            titre="Alternance Chef de Projet IT",
            entreprise="Sopra Steria",
            localisation="Paris",
            url="https://example.com/jobs/1",
            description="Agile Scrum Jira SQL",
            type_contrat="Alternance",
            source="LinkedIn",
            score=92,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        job_id = job.id

    # Owner exceeds Free plan limit (5) without hitting 402
    for _ in range(7):
        resp = client.post(
            f"/api/jobs/{job_id}/tailor",
            headers=headers,
            json={"questions": ["Quel est votre rythme ?"], "lang": "fr"},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["provider"] == "template"
        assert "Quel est votre rythme ?" in data["screening_answers"]

    # Admin overview accessible to owner
    adm = client.get("/api/admin/overview", headers=headers)
    assert adm.status_code == 200
    assert adm.json()["total_users"] == 1


def test_paying_user_quota_dev_upgrade_and_admin_block(client: TestClient):
    _register(client, "owner@jobboot.test", full_name="Owner")
    user_auth = _register(client, "customer@example.com", full_name="Paying Customer")
    assert user_auth["user"]["is_owner"] is False
    assert user_auth["user"]["plan"] == "free"

    headers = {"Authorization": f"Bearer {user_auth['access_token']}"}

    # Customer blocked from owner admin
    assert client.get("/api/admin/overview", headers=headers).status_code == 403

    from app.database import SessionLocal
    from app.models import JobOfferRecord

    with SessionLocal() as db:
        job = JobOfferRecord(
            user_id=user_auth["user"]["id"],
            offer_hash="hash-cust-1",
            titre="Alternant Business Analyst",
            entreprise="Alten",
            localisation="Paris",
            url="https://example.com/jobs/2",
            description="SQL Jira",
            type_contrat="Alternance",
            source="WTTJ",
            score=84,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        job_id = job.id

    # Free tier allows 5 AI tailorings, blocks 6th with 402
    # (questions differentes a chaque fois : un payload identique est servi par le cache tailor)
    for i in range(5):
        assert client.post(f"/api/jobs/{job_id}/tailor", headers=headers, json={"questions": [f"Question {i}?"], "lang": "en"}).status_code == 200
    blocked = client.post(f"/api/jobs/{job_id}/tailor", headers=headers, json={"questions": ["Question 5?"], "lang": "en"})
    assert blocked.status_code == 402

    # Upgrade to Pro in dev mode -> unlocks 6th tailoring
    up = client.post("/api/billing/dev-activate", headers=headers, json={"plan": "pro"})
    assert up.status_code == 200
    assert up.json()["plan"] == "pro"
    assert client.post(f"/api/jobs/{job_id}/tailor", headers=headers, json={"questions": ["Question 5?"], "lang": "en"}).status_code == 200


def test_stripe_webhook_signature_and_subscription_lifecycle(client: TestClient, monkeypatch):
    user_auth = _register(client, "stripeuser@example.com", full_name="Stripe User")
    uid = user_auth["user"]["id"]
    headers = {"Authorization": f"Bearer {user_auth['access_token']}"}

    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_secret")
    from app.settings import get_settings
    get_settings.cache_clear()

    def sign(payload_bytes: bytes) -> str:
        ts = int(time.time())
        signed = f"{ts}.{payload_bytes.decode('utf-8')}".encode("utf-8")
        sig = hmac.new(b"whsec_test_secret", signed, hashlib.sha256).hexdigest()
        return f"t={ts},v1={sig}"

    # Invalid signature must fail 400
    bad = client.post(
        "/api/billing/webhook",
        content=b"{}",
        headers={"Stripe-Signature": "t=1,v1=invalid"},
    )
    assert bad.status_code == 400

    # Valid checkout.session.completed upgrades to turbo
    evt1 = json.dumps({
        "id": "evt_1",
        "type": "checkout.session.completed",
        "data": {
            "object": {
                "customer": "cus_test_123",
                "subscription": "sub_test_123",
                "metadata": {"user_id": str(uid), "target_plan": "turbo"},
            }
        },
    }).encode("utf-8")
    r1 = client.post("/api/billing/webhook", content=evt1, headers={"Stripe-Signature": sign(evt1)})
    assert r1.status_code == 200
    assert client.get("/api/auth/me", headers=headers).json()["plan"] == "turbo"

    # Subscription deleted downgrades to free
    evt2 = json.dumps({
        "id": "evt_2",
        "type": "customer.subscription.deleted",
        "data": {"object": {"customer": "cus_test_123", "status": "canceled"}},
    }).encode("utf-8")
    r2 = client.post("/api/billing/webhook", content=evt2, headers={"Stripe-Signature": sign(evt2)})
    assert r2.status_code == 200
    assert client.get("/api/auth/me", headers=headers).json()["plan"] == "free"


def test_cv_upload_context_import_email_apply_and_extension_flow(client: TestClient):
    auth = _register(client, "owner@jobboot.test", full_name="Anis")
    jwt_headers = {"Authorization": f"Bearer {auth['access_token']}"}
    ext_headers = {"X-Extension-Key": auth["user"]["extension_api_key"]}

    # Upload d'un PDF généré en mémoire + import d'un context.json synthétique
    # (ne dépend plus des fichiers personnels cv.pdf / context.json, gitignorés)
    import io

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate

    _styles = getSampleStyleSheet()
    _buf = io.BytesIO()
    SimpleDocTemplate(_buf, pagesize=A4).build(
        [
            Paragraph("Anis Test", _styles["Heading1"]),
            Paragraph("Python SQL FastAPI Docker Agile Scrum", _styles["Normal"]),
        ]
    )
    r_cv = client.post(
        "/api/profile/cv",
        headers=jwt_headers,
        files={"file": ("cv.pdf", io.BytesIO(_buf.getvalue()), "application/pdf")},
    )
    assert r_cv.status_code == 200
    assert len(r_cv.json()["cv_stack"]) > 0

    _ctx_payload = {
        "recherche": {
            "niveau": "alternant",
            "postes_cibles": ["Assistant Chef de Projet IT"],
            "type_contrat": ["Alternance"],
        },
        "entreprises_bac3_friendly_prioritaires": ["Sopra Steria"]
        + [f"Entreprise prioritaire {i}" for i in range(14)],
        "entreprises_cibles_secondaires": [f"Entreprise secondaire {i}" for i in range(20)],
    }
    r_ctx = client.post(
        "/api/profile/import-context",
        headers=jwt_headers,
        files={
            "file": (
                "context.json",
                io.BytesIO(json.dumps(_ctx_payload).encode("utf-8")),
                "application/json",
            )
        },
    )
    assert r_ctx.status_code == 200
    assert r_ctx.json()["level"] == "alternant"
    assert len(r_ctx.json()["target_companies"]) >= 15

    # Extension profile + autofill + log-application + duplicate check
    ep = client.get("/api/extension/profile", headers=ext_headers)
    assert ep.status_code == 200
    assert ep.json()["autofill"]["email"] == "owner@jobboot.test"

    af = client.post(
        "/api/extension/autofill-answers",
        headers=ext_headers,
        json={
            "page_url": "https://jobs.lever.co/example/123",
            "job_title": "Alternant PMO",
            "company": "Devoteam",
            "fields": ["Quel est votre rythme d'alternance ?", "Pourquoi nous rejoindre ?"],
            "lang": "fr",
        },
    )
    assert af.status_code == 200
    assert "Quel est votre rythme d'alternance ?" in af.json()["answers"]

    logged = client.post(
        "/api/extension/log-application",
        headers=ext_headers,
        json={
            "page_url": "https://jobs.lever.co/example/123?utm_source=test",
            "job_title": "Alternant PMO",
            "company": "Devoteam",
            "status": "applied",
        },
    )
    assert logged.status_code == 200

    chk = client.get(
        "/api/extension/check-applied?url=https://jobs.lever.co/example/123",
        headers=ext_headers,
    )
    assert chk.status_code == 200
    assert chk.json()["already_applied"] is True

    # Dry-run Email Apply
    from app.database import SessionLocal
    from app.models import JobOfferRecord

    with SessionLocal() as db:
        job = JobOfferRecord(
            user_id=auth["user"]["id"],
            offer_hash="hash-email-1",
            titre="Alternant Consultant ERP",
            entreprise="Talan",
            url="https://example.com/talan",
            recruiter_email="jobs@talan.example",
            type_contrat="Alternance",
            source="LaBonneAlternance",
            score=90,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        jid = job.id

    em = client.post(
        f"/api/jobs/{jid}/apply-email",
        headers=jwt_headers,
        json={"to_email": "jobs@talan.example", "lang": "fr", "dry_run": True},
    )
    assert em.status_code == 200
    assert em.json()["delivery"]["status"] == "dry_run"
    assert em.json()["delivery"]["attachment"] == "cv.pdf"


def test_auth_edge_cases(client: TestClient):
    _register(client, "edge@example.com", full_name="Edge User")

    # Duplicate registration returns 400
    dup = client.post(
        "/api/auth/register",
        json={"email": "edge@example.com", "password": "Password123!", "full_name": "Dup", "preferred_lang": "fr"},
    )
    assert dup.status_code == 400

    # Wrong password login returns 401
    bad_login = client.post("/api/auth/login", json={"email": "edge@example.com", "password": "WrongPass!"})
    assert bad_login.status_code == 401

    # Unknown user login returns 401
    unknown = client.post("/api/auth/login", json={"email": "nope@example.com", "password": "Password123!"})
    assert unknown.status_code == 401

    # Invalid token returns 401
    bad_token = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid.token.here"})
    assert bad_token.status_code == 401

    # Missing token returns 401 (ni Bearer, ni cookie httpOnly)
    client.cookies.clear()
    no_token = client.get("/api/auth/me")
    assert no_token.status_code == 401


def test_billing_edge_cases(client: TestClient, monkeypatch):
    auth = _register(client, "billingedge@example.com", full_name="Billing Edge")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # Dev activation upgrades plan
    ok = client.post("/api/billing/dev-activate", headers=headers, json={"plan": "pro"})
    assert ok.status_code == 200
    assert ok.json()["plan"] == "pro"

    # Dev activation disabled when Stripe key present
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_fake")
    from app.settings import get_settings
    get_settings.cache_clear()
    disabled = client.post("/api/billing/dev-activate", headers=headers, json={"plan": "turbo"})
    assert disabled.status_code == 403

    # Billing plans endpoint responds
    plans = client.get("/api/billing/plans", headers=headers)
    assert plans.status_code == 200

    # Webhook without signature rejected
    no_sig = client.post("/api/billing/webhook", content=b"{}", headers={})
    assert no_sig.status_code in (400, 401, 403, 503)

    # Extension key rotation returns a new key
    before = auth["user"]["extension_api_key"]
    rot = client.post("/api/auth/rotate-extension-key", headers=headers)
    assert rot.status_code == 200
    assert rot.json()["extension_api_key"] != before


def test_profile_and_applications_crud(client: TestClient):
    auth = _register(client, "crud@example.com", full_name="CRUD User")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # Profile get/update
    prof = client.get("/api/profile", headers=headers)
    assert prof.status_code == 200
    upd = client.put("/api/profile", headers=headers, json={"target_roles": ["Data Analyst"], "min_score": 70})
    assert upd.status_code == 200

    # Create application
    created = client.post(
        "/api/applications",
        headers=headers,
        json={"titre": "Data Analyst", "entreprise": "Acme", "status": "saved"},
    )
    assert created.status_code == 201
    app_id = created.json()["id"]

    # List applications
    lst = client.get("/api/applications", headers=headers)
    assert lst.status_code == 200
    data = lst.json()
    items = data if isinstance(data, list) else data.get("items", data.get("applications", []))
    assert any(a["id"] == app_id for a in items)

    # Update application
    patched = client.patch(f"/api/applications/{app_id}", headers=headers, json={"status": "applied"})
    assert patched.status_code == 200
    assert patched.json()["status"] == "applied"

    # Delete application
    deleted = client.delete(f"/api/applications/{app_id}", headers=headers)
    assert deleted.status_code == 204


def test_public_match_check_and_tailor_insights(client: TestClient):
    res = client.post(
        "/api/public/match-check",
        json={
            "cv_text": "Python, FastAPI, React, Docker developer",
            "job_description": "Looking for Python, FastAPI, React, Docker, Kubernetes, PostgreSQL",
            "lang": "en",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert 0 <= body["score"] <= 100
    assert "python" in body["matched_keywords"]
    assert "kubernetes" in body["missing_keywords"]
    assert len(body["tips"]) >= 1


def test_tailored_cv_pdf_download(client: TestClient):
    auth = _register(client, "cvpdf@example.com", full_name="Anis Test")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    from app.database import SessionLocal
    from app.models import JobOfferRecord

    with SessionLocal() as db:
        job = JobOfferRecord(
            user_id=auth["user"]["id"],
            offer_hash="pdf_test_hash_1",
            titre="Backend Python Engineer",
            entreprise="Alan",
            localisation="Paris",
            url="https://example.com/alan-python",
            description="Looking for Python, FastAPI, PostgreSQL, Docker.",
            source="Lever",
            score=92,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        jid = job.id

    pdf_resp = client.post(
        f"/api/jobs/{jid}/tailored-cv",
        headers=headers,
        json={"questions": [], "lang": "fr"},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert pdf_resp.content.startswith(b"%PDF-")


def test_billing_checkout_and_portal_endpoints_do_not_500(client: TestClient):
    """Regression: FRONTEND_URL manquant dans Settings -> 500 sur tout checkout/portal."""
    owner_auth = _register(client, "owner@jobboot.test", full_name="Owner")
    owner_headers = {"Authorization": f"Bearer {owner_auth['access_token']}"}

    user_auth = _register(client, "checkout@example.com", full_name="Checkout User")
    headers = {"Authorization": f"Bearer {user_auth['access_token']}"}

    # Owner: bypass gratuit, sans appel Stripe
    r_owner = client.post("/api/billing/checkout", headers=owner_headers, json={"plan": "pro"})
    assert r_owner.status_code == 200, r_owner.text
    assert r_owner.json()["mode"] == "owner_bypass"
    assert r_owner.json()["url"].startswith("http://localhost:3000")

    r_portal = client.post("/api/billing/portal", headers=owner_headers)
    assert r_portal.status_code == 200, r_portal.text
    assert r_portal.json()["mode"] == "owner_bypass"

    # User standard sans Stripe configuré (dev): mode dev_test, pas de 500
    r_user = client.post("/api/billing/checkout", headers=headers, json={"plan": "turbo"})
    assert r_user.status_code == 200, r_user.text
    assert r_user.json()["mode"] == "dev_test"
    assert r_user.json()["url"].startswith("http://localhost:3000")

    # Portal sans profil Stripe: erreur propre 400, pas 500
    r_portal_user = client.post("/api/billing/portal", headers=headers)
    assert r_portal_user.status_code == 400, r_portal_user.text


def test_annual_billing_cycle_and_turbo_fair_use(client: TestClient, monkeypatch):
    """Vérifie le support billing_cycle annual/monthly, la résolution de price_id et les plafonds fair-use Turbo."""
    from app.services import billing_service
    from app.settings import PLAN_CONFIGS, get_settings

    user_auth = _register(client, "annual@example.com", full_name="Annual User")
    headers = {"Authorization": f"Bearer {user_auth['access_token']}"}

    r_annual = client.post(
        "/api/billing/checkout",
        headers=headers,
        json={"plan": "pro", "billing_cycle": "annual"},
    )
    assert r_annual.status_code == 200, r_annual.text
    body = r_annual.json()
    assert body["mode"] == "dev_test"
    assert body["billing_cycle"] == "annual"
    assert "cycle=annual" in body["url"]

    r_invalid = client.post(
        "/api/billing/checkout",
        headers=headers,
        json={"plan": "pro", "billing_cycle": "weekly"},
    )
    assert r_invalid.status_code == 422

    settings = get_settings()
    monkeypatch.setattr(settings, "stripe_price_pro", "price_pro_monthly")
    monkeypatch.setattr(settings, "stripe_price_turbo", "price_turbo_monthly")
    monkeypatch.setattr(settings, "stripe_price_pro_annual", "price_pro_annual")
    monkeypatch.setattr(settings, "stripe_price_turbo_annual", "price_turbo_annual")

    assert billing_service._price_id_for_plan("pro", "monthly") == "price_pro_monthly"
    assert billing_service._price_id_for_plan("pro", "annual") == "price_pro_annual"
    assert billing_service._price_id_for_plan("turbo", "annual") == "price_turbo_annual"
    assert billing_service._plan_for_price_id("price_pro_annual") == "pro"
    assert billing_service._plan_for_price_id("price_turbo_annual") == "turbo"

    # Fair-use caps protect unit economics on Turbo
    assert PLAN_CONFIGS["turbo"]["ai_tailorings_per_month"] <= 2_000
    assert PLAN_CONFIGS["pro"]["annual_price_eur"] == 180
    assert PLAN_CONFIGS["turbo"]["annual_price_eur"] == 372


def test_tailored_cv_pdf_consumes_ai_quota(client: TestClient):
    """Regression: /tailored-cv générait un PDF IA sans consommer le quota ai_tailor."""
    auth = _register(client, "cvquota@example.com", full_name="Quota CV")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    from app.database import SessionLocal
    from app.models import JobOfferRecord

    with SessionLocal() as db:
        job = JobOfferRecord(
            user_id=auth["user"]["id"],
            offer_hash="pdf_quota_hash_1",
            titre="Backend Python Engineer",
            entreprise="Alan",
            localisation="Paris",
            url="https://example.com/alan-python-quota",
            description="Looking for Python, FastAPI, PostgreSQL, Docker.",
            source="Lever",
            score=92,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        jid = job.id

    # Épuiser le quota gratuit ai_tailor (5/mois) via l'endpoint /tailor
    # (payloads uniques : les identiques sont servis par le cache tailor)
    for i in range(5):
        resp = client.post(f"/api/jobs/{jid}/tailor", headers=headers, json={"questions": [f"Question PDF {i}?"], "lang": "fr"})
        assert resp.status_code == 200, resp.text

    # Le PDF sur mesure doit désormais être refusé (402), comme /tailor
    pdf_resp = client.post(f"/api/jobs/{jid}/tailored-cv", headers=headers, json={"questions": ["Question PDF finale?"], "lang": "fr"})
    assert pdf_resp.status_code == 402, pdf_resp.text


def test_jobs_pagination_and_sql_search(client: TestClient):
    auth = _register(client, "pagination@example.com", full_name="Pagination")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    from app.database import SessionLocal
    from app.models import JobOfferRecord

    with SessionLocal() as db:
        for i, (titre, score) in enumerate([("Alpha Backend", 90), ("Beta Frontend", 80), ("Gamma Data", 70)]):
            db.add(
                JobOfferRecord(
                    user_id=auth["user"]["id"],
                    offer_hash=f"page-hash-{i}",
                    titre=titre,
                    entreprise="Acme",
                    localisation="Paris",
                    url=f"https://example.com/{i}",
                    description="desc",
                    type_contrat="Alternance",
                    source="Test",
                    score=score,
                )
            )
        db.commit()

    page1 = client.get("/api/jobs?limit=2&offset=0", headers=headers)
    assert page1.status_code == 200, page1.text
    assert page1.json()["total"] == 3
    assert len(page1.json()["jobs"]) == 2
    assert page1.json()["jobs"][0]["titre"] == "Alpha Backend"

    page2 = client.get("/api/jobs?limit=2&offset=2", headers=headers)
    assert page2.json()["total"] == 3
    assert {j["titre"] for j in page2.json()["jobs"]} == {"Gamma Data"}

    searched = client.get("/api/jobs?search=alpha", headers=headers)
    assert searched.json()["total"] == 1
    assert searched.json()["jobs"][0]["titre"] == "Alpha Backend"


def test_cookie_auth_and_logout(client: TestClient):
    r = client.post(
        "/api/auth/register",
        json={"email": "cookie@example.com", "password": "Password123!", "full_name": "Cookie", "preferred_lang": "fr"},
    )
    assert r.status_code == 201, r.text
    assert "HttpOnly" in r.headers.get("set-cookie", "")
    assert client.cookies.get("jb_access_token")

    me = client.get("/api/auth/me")  # cookie seul, sans header Authorization
    assert me.status_code == 200, me.text
    assert me.json()["email"] == "cookie@example.com"

    out = client.post("/api/auth/logout")
    assert out.status_code == 200, out.text
    assert client.get("/api/auth/me").status_code == 401


def test_password_reset_flow_and_session_revocation(client: TestClient, monkeypatch):
    import app.routers.auth as auth_router

    auth = _register(client, "resetme@example.com", password="Password123!", full_name="Reset Me")
    old_headers = {"Authorization": f"Bearer {auth['access_token']}"}
    assert client.get("/api/auth/me", headers=old_headers).status_code == 200

    captured: dict[str, str] = {}

    def _capture(user, token):
        captured["token"] = token
        return {"status": "dry_run"}

    monkeypatch.setattr(auth_router, "send_password_reset_email", _capture)

    # Email inconnu : même réponse générique (anti-énumération), aucun token émis
    unknown = client.post("/api/auth/forgot-password", json={"email": "ghost@example.com"})
    assert unknown.status_code == 200
    assert unknown.json()["status"] == "ok"
    assert "token" not in captured

    r = client.post("/api/auth/forgot-password", json={"email": "resetme@example.com"})
    assert r.status_code == 200, r.text
    raw_token = captured["token"]
    assert len(raw_token) >= 32

    reset = client.post("/api/auth/reset-password", json={"token": raw_token, "new_password": "NewPassword123!"})
    assert reset.status_code == 200, reset.text

    # Usage unique : rejeu refusé
    replay = client.post("/api/auth/reset-password", json={"token": raw_token, "new_password": "AnotherPass123!"})
    assert replay.status_code == 400

    # Session antérieure révoquée (version de mot de passe)
    assert client.get("/api/auth/me", headers=old_headers).status_code == 401

    # Ancien mot de passe refusé, nouveau accepté
    assert client.post("/api/auth/login", json={"email": "resetme@example.com", "password": "Password123!"}).status_code == 401
    login = client.post("/api/auth/login", json={"email": "resetme@example.com", "password": "NewPassword123!"})
    assert login.status_code == 200, login.text
    new_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=new_headers).status_code == 200


def test_discover_async_enqueue_when_redis_configured(client: TestClient, monkeypatch):
    import app.routers.jobs as jobs_router
    from app.settings import get_settings

    monkeypatch.setenv("REDIS_URL", "redis://fake:6379/0")
    get_settings.cache_clear()

    enqueued: list[tuple] = []
    monkeypatch.setattr(jobs_router, "_enqueue_discovery", lambda *a: enqueued.append(a))

    auth = _register(client, "asyncdisc@example.com", full_name="Async Disc")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    r = client.post("/api/jobs/discover", headers=headers, json={"max_queries": 2})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["queue_mode"] == "async"
    assert body["status"] == "queued"
    assert enqueued and enqueued[0][1] == body["run_id"]

    jobs = client.get("/api/jobs", headers=headers)
    assert jobs.json()["recent_runs"][0]["status"] == "queued"
    assert jobs.json()["recent_runs"][0]["id"] == body["run_id"]


def test_run_discovery_task_executes_with_stubbed_pipeline(client: TestClient, monkeypatch):
    auth = _register(client, "taskdisc@example.com", full_name="Task Disc")

    from app.database import SessionLocal
    from app.models import ScrapeRun

    with SessionLocal() as db:
        run = ScrapeRun(user_id=auth["user"]["id"], status="queued")
        db.add(run)
        db.commit()
        db.refresh(run)
        run_id = run.id

    def _fake_discovery(db, user, profile, max_queries=3, sources_override=None, existing_run=None):
        existing_run.status = "completed"
        existing_run.total_raw = 7
        existing_run.total_saved = 3
        db.commit()
        return existing_run

    monkeypatch.setattr("app.services.scraper_service.run_discovery_for_user", _fake_discovery)

    from app.tasks import run_discovery_task

    result = run_discovery_task.run(auth["user"]["id"], run_id)
    assert result["run_id"] == run_id
    assert result["status"] == "completed"
    assert result["total_saved"] == 3

    with SessionLocal() as db:
        assert db.get(ScrapeRun, run_id).status == "completed"


def test_sentry_dsn_and_frontend_url_settings_are_read(monkeypatch):
    monkeypatch.setenv("SENTRY_DSN", "https://public@example.sentry.io/1")
    monkeypatch.setenv("FRONTEND_URL", "https://app.jobboot.example")
    from app.settings import get_settings

    get_settings.cache_clear()
    settings = get_settings()
    assert settings.sentry_dsn == "https://public@example.sentry.io/1"
    assert settings.frontend_url == "https://app.jobboot.example"


def test_freshness_classification_and_endpoint(client: TestClient, monkeypatch):
    from app.services.freshness_service import classify_freshness

    assert classify_freshness(404, "") == "expired"
    assert classify_freshness(410, "") == "expired"
    assert classify_freshness(403, "captcha") == "unknown"
    assert classify_freshness(500, "") == "unknown"
    assert classify_freshness(200, "Cette offre n'est plus disponible.") == "expired"
    assert classify_freshness(200, "Postulez dès maintenant !") == "active"

    auth = _register(client, "freshness@example.com", full_name="Fresh")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    from app.database import SessionLocal
    from app.models import JobOfferRecord

    with SessionLocal() as db:
        created_ids = {}
        for key, url in [("gone", "https://example.com/gone"), ("live", "https://example.com/live"), ("blocked", "https://example.com/blocked")]:
            job = JobOfferRecord(
                user_id=auth["user"]["id"],
                offer_hash=f"fresh-{key}",
                titre=f"Offre {key}",
                entreprise="Acme",
                localisation="Paris",
                url=url,
                description="desc",
                type_contrat="Alternance",
                source="Test",
                score=80,
            )
            db.add(job)
            db.flush()
            created_ids[key] = job.id
        db.commit()

    def _fake_fetch(url: str):
        if "gone" in url:
            return 404, ""
        if "blocked" in url:
            return 403, "captcha"
        return 200, "Offre active, postulez !"

    monkeypatch.setattr("app.services.freshness_service.fetch_offer_page", _fake_fetch)

    r = client.post("/api/jobs/check-freshness?limit=10", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["checked"] == 3
    assert body["expired"] == 1
    assert body["active"] == 1
    assert body["unknown"] == 1
    assert body["expired_ids"] == [created_ids["gone"]]

    # Par défaut les offres fermées sont exclues ; include_closed les réaffiche
    assert client.get("/api/jobs", headers=headers).json()["total"] == 2
    all_jobs = client.get("/api/jobs?include_closed=true", headers=headers).json()
    assert all_jobs["total"] == 3
    closed = [j for j in all_jobs["jobs"] if j["is_closed"]]
    assert [j["id"] for j in closed] == [created_ids["gone"]]


def test_cv_storage_s3_roundtrip_with_fake_client(monkeypatch):
    import io as _io

    monkeypatch.setenv("S3_BUCKET", "test-cvs")
    from app.settings import get_settings

    get_settings.cache_clear()

    from app.services import storage_service

    stored: dict = {}

    class _FakeS3:
        def put_object(self, Bucket, Key, Body, ContentType):
            stored.update(bucket=Bucket, key=Key, body=Body, content_type=ContentType)

        def get_object(self, Bucket, Key):
            assert Bucket == stored["bucket"] and Key == stored["key"]
            return {"Body": _io.BytesIO(stored["body"])}

        def delete_object(self, Bucket, Key):
            stored["deleted"] = (Bucket, Key)

    monkeypatch.setattr(storage_service, "_s3_client", lambda: _FakeS3())

    path = storage_service.save_cv(7, "mon cv.pdf", b"%PDF-fake-content")
    assert path.startswith("s3://test-cvs/users/7/")
    assert stored["bucket"] == "test-cvs"
    assert stored["body"] == b"%PDF-fake-content"

    assert storage_service.read_cv_bytes(path) == b"%PDF-fake-content"

    storage_service.delete_cv(path)
    assert stored["deleted"][1] == stored["key"]

    # Chemin local inexistant : lecture/delete best-effort sans exception
    assert storage_service.read_cv_bytes("/nonexistent/cv.pdf") is None
    storage_service.delete_cv("/nonexistent/cv.pdf")




