"""Tests de durcissement : headers, SSRF, cles hashees, throttling login, suppression de compte."""

import hashlib
import os
import socket
import sys

import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(PROJECT_ROOT, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_hardening.db"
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
        # Le limiteur global (120/min/IP partagee par tous les tests) est
        # neutralise ici : le throttling par email est teste explicitement.
        stack = main_mod.app.middleware_stack
        seen = set()
        while stack is not None and id(stack) not in seen:
            seen.add(id(stack))
            if stack.__class__.__name__ == "RateLimitMiddleware":
                stack.limit = 1_000_000
                stack._buckets.clear()
            stack = getattr(stack, "app", None)
        yield c


def _register(client: TestClient, email: str, password: str = "Password123!", full_name: str = "Hardening Test"):
    r = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "full_name": full_name, "preferred_lang": "fr"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_security_headers_and_no_store_on_auth(client: TestClient):
    health = client.get("/api/health")
    assert health.status_code == 200
    headers = {k.lower(): v for k, v in health.headers.items()}
    assert headers.get("x-content-type-options") == "nosniff"
    assert headers.get("x-frame-options") == "DENY"
    assert "referrer-policy" in headers
    assert "content-security-policy" in headers
    assert "default-src 'none'" in headers["content-security-policy"]

    me = client.get("/api/auth/me")
    assert me.status_code == 401
    assert "no-store" in me.headers.get("cache-control", "")


def test_plans_endpoint_is_cacheable(client: TestClient):
    r = client.get("/api/billing/plans")
    assert r.status_code == 200
    assert r.headers.get("cache-control") == "public, max-age=300"


def test_extension_key_is_hashed_and_masked_after_register(client: TestClient):
    auth = _register(client, "extkey@example.com")
    raw_key = auth["user"]["extension_api_key"]
    assert raw_key.startswith("jb_ext_")
    user_id = auth["user"]["id"]

    from app.database import SessionLocal
    from app.models import User

    with SessionLocal() as db:
        stored = db.get(User, user_id)
        assert stored.extension_api_key != raw_key
        assert stored.extension_api_key_hash == hashlib.sha256(raw_key.encode()).hexdigest()

    # La cle en clair fonctionne toujours via le header d'extension.
    ok = client.get("/api/extension/profile", headers={"X-Extension-Key": raw_key})
    assert ok.status_code == 200, ok.text

    # /me ne re-expose jamais la cle : chaine vide + indice.
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {auth['access_token']}"})
    assert me.status_code == 200
    assert me.json()["extension_api_key"] == ""
    assert me.json()["extension_api_key_hint"].startswith("jb_ext_")

    # Rotation : nouvelle cle claire retournee une fois, l'ancienne meurt.
    rotated = client.post(
        "/api/auth/rotate-extension-key",
        headers={"Authorization": f"Bearer {auth['access_token']}"},
    )
    assert rotated.status_code == 200
    new_key = rotated.json()["extension_api_key"]
    assert new_key.startswith("jb_ext_") and new_key != raw_key
    assert client.get("/api/extension/profile", headers={"X-Extension-Key": raw_key}).status_code == 401
    assert client.get("/api/extension/profile", headers={"X-Extension-Key": new_key}).status_code == 200


def test_login_throttle_locks_after_repeated_failures(client: TestClient):
    _register(client, "throttle@example.com")
    for _ in range(10):
        r = client.post("/api/auth/login", json={"email": "throttle@example.com", "password": "WrongPass123!"})
        assert r.status_code == 401, r.text
    locked = client.post("/api/auth/login", json={"email": "throttle@example.com", "password": "WrongPass123!"})
    assert locked.status_code == 429
    # Meme le bon mot de passe est refuse pendant le verrouillage.
    still_locked = client.post("/api/auth/login", json={"email": "throttle@example.com", "password": "Password123!"})
    assert still_locked.status_code == 429


def test_weak_passwords_rejected(client: TestClient):
    too_short = client.post(
        "/api/auth/register",
        json={"email": "weak1@example.com", "password": "Ab1!", "full_name": "W", "preferred_lang": "fr"},
    )
    assert too_short.status_code == 422
    no_digit = client.post(
        "/api/auth/register",
        json={"email": "weak2@example.com", "password": "onlylettershere", "full_name": "W", "preferred_lang": "fr"},
    )
    assert no_digit.status_code == 422


def test_delete_account_requires_password_and_removes_user(client: TestClient):
    auth = _register(client, "delete-me@example.com")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    raw_key = auth["user"]["extension_api_key"]

    wrong = client.request("DELETE", "/api/auth/me", headers=headers, json={"password": "WrongPass123!"})
    assert wrong.status_code == 401

    deleted = client.request("DELETE", "/api/auth/me", headers=headers, json={"password": "Password123!"})
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["status"] == "deleted"

    login = client.post("/api/auth/login", json={"email": "delete-me@example.com", "password": "Password123!"})
    assert login.status_code == 401
    assert client.get("/api/extension/profile", headers={"X-Extension-Key": raw_key}).status_code == 401

    # L'evenement d'audit survit a la suppression du compte.
    from app.database import SessionLocal
    from app.models import AuditEvent
    from sqlalchemy import select

    with SessionLocal() as db:
        events = db.scalars(
            select(AuditEvent).where(AuditEvent.event_type == "account_deleted")
        ).all()
    assert len(events) == 1
    assert events[0].user_id == auth["user"]["id"]


def test_ssrf_guard_blocks_non_public_urls():
    from app.services.url_guard import is_safe_public_url, validate_public_url

    for url in [
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://localhost:8000/api/health",
        "http://service.local/jobs",
        "ftp://example.com/jobs",
        "https://user:pass@example.com/jobs",
        "https://example.com:22/jobs",
        "",
    ]:
        assert not is_safe_public_url(url), url
        with pytest.raises(ValueError):
            validate_public_url(url)

    # IP litterale publique : OK sans DNS.
    assert is_safe_public_url("https://93.184.216.34/jobs/1")

    # Domaine resolvant vers du prive : bloque.
    original = socket.getaddrinfo

    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    socket.getaddrinfo = fake_getaddrinfo
    try:
        assert not is_safe_public_url("https://rebind.example.com/jobs")
    finally:
        socket.getaddrinfo = original


def test_freshness_fetch_blocks_private_url_without_network():
    from app.services.freshness_service import fetch_offer_page

    with pytest.raises(ValueError):
        fetch_offer_page("http://127.0.0.1:8000/api/health")


def test_init_db_backfills_legacy_plaintext_extension_keys(tmp_path):
    from sqlalchemy import create_engine, text

    from app.database import init_db

    db_file = tmp_path / "legacy.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}")
    with eng.begin() as conn:
        conn.execute(
            text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(255), extension_api_key VARCHAR(128))")
        )
        conn.execute(
            text("INSERT INTO users (id, email, extension_api_key) VALUES (1, 'a@b.c', 'jb_ext_legacyrawkey123')")
        )
    init_db(eng)
    with eng.connect() as conn:
        key, key_hash = conn.execute(
            text("SELECT extension_api_key, extension_api_key_hash FROM users WHERE id = 1")
        ).fetchone()
    assert key != "jb_ext_legacyrawkey123"
    assert key.startswith("hashed:")
    assert key_hash == hashlib.sha256(b"jb_ext_legacyrawkey123").hexdigest()


def test_celery_beat_schedules_nightly_freshness():
    from app.celery_app import celery_app

    schedule = celery_app.conf.beat_schedule
    assert "nightly-freshness-check" in schedule
    assert schedule["nightly-freshness-check"]["task"] == "jobboot.check_freshness_all"
    assert celery_app.conf.task_routes["jobboot.check_freshness_all"]["queue"] == "scraping"
    assert schedule["daily-discovery-digest"]["task"] == "jobboot.scheduled_discovery_all"
    assert celery_app.conf.task_routes["jobboot.scheduled_discovery_all"]["queue"] == "scraping"

    from app.tasks import check_freshness_all_task, scheduled_discovery_all_task

    assert check_freshness_all_task.name == "jobboot.check_freshness_all"
    assert scheduled_discovery_all_task.name == "jobboot.scheduled_discovery_all"


def test_tailor_cache_avoids_reconsuming_quota(client: TestClient):
    auth = _register(client, "tailorcache@example.com")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    from app.database import SessionLocal
    from app.models import JobOfferRecord

    with SessionLocal() as db:
        job = JobOfferRecord(
            user_id=auth["user"]["id"],
            offer_hash="cache-hash-1",
            titre="Chef de projet IT",
            entreprise="Sopra",
            localisation="Paris",
            url="https://example.com/jobs/cache",
            description="Agile Scrum SQL",
            type_contrat="Alternance",
            source="Test",
            score=80,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        job_id = job.id

    payload = {"questions": ["Quel rythme ?"], "lang": "fr"}
    assert client.post(f"/api/jobs/{job_id}/tailor", headers=headers, json=payload).status_code == 200
    assert client.post(f"/api/jobs/{job_id}/tailor", headers=headers, json=payload).status_code == 200
    me = client.get("/api/auth/me", headers=headers).json()
    assert me["usage"]["used"]["ai_tailorings_this_month"] == 1

    other = {"questions": ["Quelle disponibilite ?"], "lang": "fr"}
    assert client.post(f"/api/jobs/{job_id}/tailor", headers=headers, json=other).status_code == 200
    me = client.get("/api/auth/me", headers=headers).json()
    assert me["usage"]["used"]["ai_tailorings_this_month"] == 2


def test_email_verification_flow(client: TestClient):
    auth = _register(client, "verifyme@example.com")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    assert auth["user"]["email_verified"] is False

    from app.database import SessionLocal
    from app.models import User
    from app.security import create_email_verification_token
    from sqlalchemy import select

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == "verifyme@example.com"))
        raw_token = create_email_verification_token(db, user)

    bad = client.post("/api/auth/verify-email", json={"token": "x" * 32})
    assert bad.status_code == 400
    ok = client.post("/api/auth/verify-email", json={"token": raw_token})
    assert ok.status_code == 200, ok.text
    me = client.get("/api/auth/me", headers=headers).json()
    assert me["email_verified"] is True

    # Token a usage unique : rejeu refuse
    replay = client.post("/api/auth/verify-email", json={"token": raw_token})
    assert replay.status_code == 400

    resend = client.post("/api/auth/resend-verification", headers=headers)
    assert resend.status_code == 200


def test_change_password_and_email(client: TestClient):
    auth = _register(client, "change-me@example.com")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    _register(client, "taken@example.com")

    wrong = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "WrongPass123!", "new_password": "BrandNew123!"},
    )
    assert wrong.status_code == 401

    changed = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "Password123!", "new_password": "BrandNew123!"},
    )
    assert changed.status_code == 200, changed.text
    new_headers = {"Authorization": f"Bearer {changed.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=new_headers).status_code == 200
    # Ancien token revoque (password_version)
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    # Nouveau mot de passe fonctionne, ancien non
    assert client.post("/api/auth/login", json={"email": "change-me@example.com", "password": "BrandNew123!"})
    assert client.post("/api/auth/login", json={"email": "change-me@example.com", "password": "Password123!"}).status_code == 401

    dup = client.post(
        "/api/auth/change-email",
        headers=new_headers,
        json={"password": "BrandNew123!", "new_email": "taken@example.com"},
    )
    assert dup.status_code == 400
    changed_email = client.post(
        "/api/auth/change-email",
        headers=new_headers,
        json={"password": "BrandNew123!", "new_email": "new-address@example.com"},
    )
    assert changed_email.status_code == 200, changed_email.text
    assert changed_email.json()["user"]["email"] == "new-address@example.com"
    assert changed_email.json()["user"]["email_verified"] is False


def test_mfa_full_flow_and_backup_codes(client: TestClient):
    import time as _time

    from app.services import totp_service

    auth = _register(client, "mfa-user@example.com")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    setup = client.post("/api/auth/mfa/setup", headers=headers)
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]
    backup_codes = setup.json()["backup_codes"]
    assert len(backup_codes) == 8
    assert setup.json()["otpauth_url"].startswith("otpauth://totp/")

    # Confirmation avec le code du pas precedent (fenetre -1) pour ne pas consommer le compteur courant
    prev_code = totp_service.current_code(secret, now=_time.time() - 30)
    assert client.post("/api/auth/mfa/confirm", headers=headers, json={"code": prev_code}).status_code == 200

    # Login : defie MFA, pas de cookie de session
    login = client.post("/api/auth/login", json={"email": "mfa-user@example.com", "password": "Password123!"})
    assert login.status_code == 200
    assert login.json()["mfa_required"] is True
    assert "access_token" not in login.json()
    mfa_token = login.json()["mfa_token"]

    wrong = client.post("/api/auth/mfa/verify", json={"mfa_token": mfa_token, "code": "000000"})
    assert wrong.status_code == 401

    now_code = totp_service.current_code(secret)
    verified = client.post("/api/auth/mfa/verify", json={"mfa_token": mfa_token, "code": now_code})
    assert verified.status_code == 200, verified.text
    assert verified.json()["access_token"]
    me_headers = {"Authorization": f"Bearer {verified.json()['access_token']}"}
    assert client.get("/api/auth/me", headers=me_headers).status_code == 200
    # Le jeton MFA n'est pas un token d'acces
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {mfa_token}"}).status_code == 401

    # Deuxieme login via code de secours (usage unique, rejeu refuse)
    backup = backup_codes[0]
    login2 = client.post("/api/auth/login", json={"email": "mfa-user@example.com", "password": "Password123!"})
    mfa_token2 = login2.json()["mfa_token"]
    ok_backup = client.post("/api/auth/mfa/verify", json={"mfa_token": mfa_token2, "code": backup})
    assert ok_backup.status_code == 200, ok_backup.text
    login3 = client.post("/api/auth/login", json={"email": "mfa-user@example.com", "password": "Password123!"})
    replay = client.post("/api/auth/mfa/verify", json={"mfa_token": login3.json()["mfa_token"], "code": backup})
    assert replay.status_code == 401

    # Desactivation avec mot de passe + autre code de secours
    disabled = client.post(
        "/api/auth/mfa/disable",
        headers=me_headers,
        json={"password": "Password123!", "code": backup_codes[1]},
    )
    assert disabled.status_code == 200, disabled.text
    login4 = client.post("/api/auth/login", json={"email": "mfa-user@example.com", "password": "Password123!"})
    assert login4.json().get("access_token")


def test_sessions_list_revoke_and_logout_revokes(client: TestClient):
    auth = _register(client, "sessions@example.com")
    token1 = auth["access_token"]
    headers1 = {"Authorization": f"Bearer {token1}"}

    sessions = client.get("/api/auth/sessions", headers=headers1)
    assert sessions.status_code == 200, sessions.text
    assert len(sessions.json()["sessions"]) >= 1
    assert sessions.json()["sessions"][0]["current"] is True

    login2 = client.post("/api/auth/login", json={"email": "sessions@example.com", "password": "Password123!"})
    token2 = login2.json()["access_token"]
    jti2 = None
    for s in client.get("/api/auth/sessions", headers=headers1).json()["sessions"]:
        if not s["current"]:
            jti2 = s["jti"]
    assert jti2
    assert client.delete(f"/api/auth/sessions/{jti2}", headers=headers1).status_code == 200
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token2}"}).status_code == 401
    assert client.get("/api/auth/me", headers=headers1).status_code == 200

    # Logout = revocation reelle du token courant
    assert client.post("/api/auth/logout", headers=headers1).status_code == 200
    assert client.get("/api/auth/me", headers=headers1).status_code == 401


def test_delete_job_scoped_to_owner(client: TestClient):
    auth = _register(client, "jobdel@example.com")
    other_auth = _register(client, "jobdel-other@example.com")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}
    other_headers = {"Authorization": f"Bearer {other_auth['access_token']}"}

    from app.database import SessionLocal
    from app.models import JobOfferRecord

    with SessionLocal() as db:
        job = JobOfferRecord(
            user_id=auth["user"]["id"],
            offer_hash="del-hash-1",
            titre="Poste a supprimer",
            entreprise="X",
            url="https://example.com/jobs/del",
            description="desc",
            source="Test",
            score=50,
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        job_id = job.id

    assert client.delete(f"/api/jobs/{job_id}", headers=other_headers).status_code == 404
    assert client.delete(f"/api/jobs/{job_id}", headers=headers).status_code == 200
    assert client.delete(f"/api/jobs/{job_id}", headers=headers).status_code == 404
    jobs = client.get("/api/jobs", headers=headers).json()
    assert jobs["total"] == 0


def test_health_ready_and_admin_analytics(client: TestClient):
    ready = client.get("/api/health/ready")
    assert ready.status_code == 200, ready.text
    assert ready.json()["db"] is True

    owner_auth = _register(client, "owner@jobboot.test", full_name="Owner")
    owner_headers = {"Authorization": f"Bearer {owner_auth['access_token']}"}
    analytics = client.get("/api/admin/analytics", headers=owner_headers)
    assert analytics.status_code == 200, analytics.text
    assert analytics.json()["signups"]["total"] >= 1

    user_auth = _register(client, "analytics-plain@example.com")
    assert client.get("/api/admin/analytics", headers={"Authorization": f"Bearer {user_auth['access_token']}"}).status_code == 403


def test_production_placeholder_secrets_are_rejected():
    from app.settings import Settings

    with pytest.raises(RuntimeError):
        Settings(
            environment="production",
            jwt_secret="CHANGE_ME_JWT_SECRET_64_CHARS",
            owner_email="CHANGE_ME_OWNER_EMAIL@example.com",
            owner_bootstrap_secret="CHANGE_ME_OWNER_SECRET_32_CHARS",
        ).validate_production_secrets()

    Settings(
        environment="production",
        jwt_secret="a" * 64,
        owner_email="owner@example.test",
        owner_bootstrap_secret="b" * 32,
    ).validate_production_secrets()


def test_metrics_endpoint_exposed():
    pytest.importorskip("prometheus_fastapi_instrumentator")
    import app.main as main_mod

    with TestClient(main_mod.app) as c:
        r = c.get("/metrics")
    assert r.status_code == 200
    assert "http" in r.text.lower()


def test_stripe_dunning_lifecycle(client: TestClient, monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_secret")
    from app.settings import get_settings

    get_settings.cache_clear()

    auth = _register(client, "dunning@example.com")
    uid = auth["user"]["id"]
    from app.database import SessionLocal
    from app.models import User

    with SessionLocal() as db:
        u = db.get(User, uid)
        u.stripe_customer_id = "cus_dunning_1"
        u.plan = "pro"
        db.commit()

    import app.services.billing_service as billing

    class FakeObj(dict):
        def to_dict(self):
            return dict(self)

    def make_event(evt_type: str):
        return {"type": evt_type, "data": {"object": FakeObj(customer="cus_dunning_1")}}

    for evt_type, expected_status in [
        ("invoice.payment_failed", "past_due"),
        ("invoice.payment_failed", "past_due"),
        ("invoice.paid", "active"),
    ]:
        monkeypatch.setattr(
            billing.stripe.Webhook,
            "construct_event",
            staticmethod(lambda payload, sig_header, secret, _e=make_event(evt_type): _e),
            raising=False,
        )
        with SessionLocal() as db:
            result = billing.process_stripe_webhook(db, b"{}", "t=1,v1=fake")
        assert result["event"] == evt_type
        with SessionLocal() as db:
            u = db.get(User, uid)
            assert u.subscription_status == expected_status


def test_alembic_heads():
    pytest.importorskip("alembic")
    import subprocess
    import sys as _sys

    backend_dir = os.path.join(PROJECT_ROOT, "backend")
    r = subprocess.run(
        [_sys.executable, "-m", "alembic", "heads"],
        cwd=backend_dir,
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "DATABASE_URL": "sqlite:///./alembic_heads_test.db"},
    )
    assert r.returncode == 0, r.stderr
    assert "(head)" in r.stdout
    assert len(r.stdout.strip().splitlines()) == 1
