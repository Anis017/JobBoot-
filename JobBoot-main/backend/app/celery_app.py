"""Celery app for background tasks (scraping, email, freshness nocturne)."""

import os

from celery import Celery
from celery.schedules import crontab

redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
celery_app = Celery("jobboot", broker=redis_url, backend=redis_url)
celery_app.conf.task_serializer = "json"
celery_app.conf.result_serializer = "json"
celery_app.conf.accept_content = ["json"]
celery_app.conf.timezone = "UTC"
# Séparation des charges : le scraping (lourd, Playwright) a sa propre queue,
# consommée par le worker dédié celery-scraper (voir docker-compose).
celery_app.conf.task_routes = {
    "jobboot.run_discovery": {"queue": "scraping"},
    "jobboot.send_email_apply": {"queue": "default"},
    "jobboot.check_freshness_all": {"queue": "scraping"},
    "jobboot.scheduled_discovery_all": {"queue": "scraping"},
}
# Verification nocturne de fraicheur des offres (ferme les offres expirees).
# Necessite UNE instance celery-beat (service dedie dans docker-compose).
celery_app.conf.beat_schedule = {
    "nightly-freshness-check": {
        "task": "jobboot.check_freshness_all",
        "schedule": crontab(hour=3, minute=17),
    },
    "daily-discovery-digest": {
        "task": "jobboot.scheduled_discovery_all",
        "schedule": crontab(hour=7, minute=13),
    },
}
