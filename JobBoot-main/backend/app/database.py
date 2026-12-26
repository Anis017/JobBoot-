"""Connexion SQLAlchemy (SQLite par défaut, prêt pour PostgreSQL via DATABASE_URL)."""

from collections.abc import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.settings import get_settings


class Base(DeclarativeBase):
    pass


def build_engine(database_url: str | None = None):
    settings = get_settings()
    url = database_url or settings.database_url
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    kwargs: dict = {
        "connect_args": connect_args,
        "future": True,
        "pool_pre_ping": True,
        "pool_recycle": 1800,
    }
    # Pool explicite (défaut SQLAlchemy 5+10 épuisé dès ~100 requêtes concurrentes — mesuré en load test).
    # Exclu pour SQLite en mémoire (StaticPool ne prend pas ces arguments).
    if not (url.startswith("sqlite") and ":memory:" in url):
        kwargs["pool_size"] = max(1, int(settings.db_pool_size))
        kwargs["max_overflow"] = max(0, int(settings.db_max_overflow))
    eng = create_engine(url, **kwargs)
    if url.startswith("sqlite") and ":memory:" not in url:
        # WAL : lectures concurrentes sans bloquer l'ecriture (dev SQLite).
        # En production multi-replicas, utiliser PostgreSQL (DATABASE_URL).
        @event.listens_for(eng, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA synchronous=NORMAL")
            cur.execute("PRAGMA busy_timeout=5000")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

    return eng


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(target_engine=None) -> None:
    from app import models  # noqa: F401
    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    # Migrations minimales pour bases existantes (create_all ne modifie pas les tables déjà créées)
    from sqlalchemy import inspect

    inspector = inspect(eng)
    _MISSING_COLUMNS = [
        ("users", "password_version", "INTEGER NOT NULL DEFAULT 0"),
        ("job_offers", "is_closed", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("users", "extension_api_key_hash", "VARCHAR(64)"),
        ("users", "email_verified", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("users", "mfa_enabled", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("users", "mfa_secret", "VARCHAR(64) NOT NULL DEFAULT ''"),
        ("users", "mfa_last_counter", "INTEGER NOT NULL DEFAULT 0"),
        ("users", "mfa_backup_code_hashes", "JSON"),
        ("candidate_profiles", "daily_digest_enabled", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("candidate_profiles", "instant_alerts_enabled", "BOOLEAN NOT NULL DEFAULT TRUE"),
        ("candidate_profiles", "alert_min_score", "INTEGER NOT NULL DEFAULT 80"),
        ("candidate_profiles", "alert_webhook_url", "VARCHAR(512) NOT NULL DEFAULT ''"),
        ("candidate_profiles", "telegram_chat_id", "VARCHAR(64) NOT NULL DEFAULT ''"),
    ]
    for table, column, ddl in _MISSING_COLUMNS:
        if not inspector.has_table(table):
            continue
        columns = {c["name"] for c in inspector.get_columns(table)}
        if column not in columns:
            with eng.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))

    _backfill_extension_key_hashes(eng)
    _ensure_indexes(eng)
    _backfill_owner_verified(eng)


def _backfill_owner_verified(eng) -> None:
    """Le compte owner configure par OWNER_EMAIL est considere verifie (migration douce)."""
    try:
        settings = get_settings()
        owner_email = (getattr(settings, "owner_email", "") or "").strip().lower()
        if not owner_email:
            return
        with eng.begin() as conn:
            conn.execute(
                text("UPDATE users SET email_verified = TRUE WHERE lower(email) = :email"),
                {"email": owner_email},
            )
    except Exception:
        pass


def _backfill_extension_key_hashes(eng) -> None:
    """Migree les cles d'extension en clair vers leur hash SHA-256 (idempotent)."""
    import hashlib

    from sqlalchemy import inspect as sa_inspect

    # Inspecteur frais : celui de init_db a pu mettre en cache les colonnes
    # d'avant l'ALTER TABLE ci-dessus.
    inspector = sa_inspect(eng)
    if not inspector.has_table("users"):
        return
    columns = {c["name"] for c in inspector.get_columns("users")}
    if "extension_api_key_hash" not in columns:
        return
    with eng.begin() as conn:
        rows = conn.execute(
            text("SELECT id, extension_api_key, extension_api_key_hash FROM users")
        ).fetchall()
        for user_id, raw_key, key_hash in rows:
            if key_hash or not raw_key or not str(raw_key).startswith("jb_ext_"):
                continue
            digest = hashlib.sha256(str(raw_key).encode("utf-8")).hexdigest()
            conn.execute(
                text("UPDATE users SET extension_api_key_hash = :h, extension_api_key = :s WHERE id = :id"),
                {"h": digest, "s": f"hashed:{digest[:24]}", "id": user_id},
            )


def _ensure_indexes(eng) -> None:
    """Index composites pour les requetes chaudes (pagination, quotas, throttling)."""
    statements = [
        "CREATE INDEX IF NOT EXISTS idx_jobs_user_score_created ON job_offers(user_id, score DESC, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_jobs_user_closed_created ON job_offers(user_id, is_closed, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_apps_user_updated ON applications(user_id, updated_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_usage_user_event_period ON usage_events(user_id, event_type, period_key)",
        "CREATE INDEX IF NOT EXISTS idx_runs_user_created ON scrape_runs(user_id, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_login_attempts_email_created ON login_attempts(email, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_login_attempts_ip_created ON login_attempts(ip, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_audit_user_created ON audit_events(user_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_sessions_user_created ON user_sessions(user_id, created_at)",
        "CREATE INDEX IF NOT EXISTS idx_tailor_cache_user_created ON tailor_cache(user_id, created_at)",
    ]
    with eng.begin() as conn:
        for stmt in statements:
            try:
                conn.execute(text(stmt))
            except Exception:
                pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
