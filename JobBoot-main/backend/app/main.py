"""Point d'entrée FastAPI du SaaS commercial JobBoot."""

import logging
import os
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from starlette.datastructures import MutableHeaders

from app.database import init_db
from app.rate_limit import RateLimitMiddleware
from app.routers import admin, applications, auth, billing, extension, health, jobs, profile
from app.settings import get_settings


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    # Fail-fast : refuse de démarrer en production avec des valeurs de remplacement
    settings.validate_production_secrets()
    os.makedirs(settings.upload_dir, exist_ok=True)
    init_db()
    yield


_settings = get_settings()
logging.basicConfig(
    level=getattr(logging, _settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("jobboot")

if getattr(_settings, "sentry_dsn", ""):
    try:
        import sentry_sdk
        from sentry_sdk.integrations.fastapi import FastApiIntegration

        sentry_sdk.init(dsn=_settings.sentry_dsn, integrations=[FastApiIntegration()])
        logger.info("Sentry initialized")
    except Exception as exc:  # pragma: no cover
        logger.warning("Sentry init failed: %s", exc)

app = FastAPI(title="JobBoot SaaS API", version="2.0.0", lifespan=lifespan)

try:
    from prometheus_fastapi_instrumentator import Instrumentator

    Instrumentator().instrument(app).expose(app)
except Exception as exc:  # pragma: no cover
    logger.warning("Prometheus instrumentation disabled: %s", exc)

_origins = [o.strip() for o in _settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_origin_regex=r"^chrome-extension://.*$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(
    RateLimitMiddleware,
    requests_per_minute=max(1, int(getattr(_settings, "rate_limit_requests_per_minute", 120) or 120)),
    redis_url=getattr(_settings, "redis_url", ""),
    trust_proxy_headers=bool(getattr(_settings, "trust_proxy_headers", False)),
)
app.add_middleware(GZipMiddleware, minimum_size=1024)


class SecurityHeadersMiddleware:
    """Headers de sécurité sur toutes les réponses (ASGI pur, n'interfère pas avec le streaming PDF)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        settings = get_settings()
        forwarded_proto = ""
        for key, val in scope.get("headers", []):
            if key == b"x-forwarded-proto":
                forwarded_proto = val.decode("latin-1")
                break
        use_hsts = settings.environment == "production" or scope.get("scheme") == "https" or forwarded_proto == "https"

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if "x-request-id" not in headers:
                    headers["X-Request-ID"] = uuid.uuid4().hex
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
                headers.setdefault(
                    "Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()"
                )
                headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
                if path not in ("/docs", "/redoc", "/openapi.json"):
                    headers.setdefault(
                        "Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
                    )
                if use_hsts:
                    headers.setdefault(
                        "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
                    )
                if path.startswith("/api/auth/") and "cache-control" not in headers:
                    headers["Cache-Control"] = "private, no-store"
            await send(message)

        await self.app(scope, receive, send_wrapper)


app.add_middleware(SecurityHeadersMiddleware)

for _router in (
    health.router,
    auth.router,
    profile.router,
    jobs.router,
    applications.router,
    billing.router,
    extension.router,
    admin.router,
):
    app.include_router(_router)
