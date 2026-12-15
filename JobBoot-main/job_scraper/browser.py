"""
Module de gestion du navigateur Playwright compatible multi-threading & multiprocessing.

Chaque thread worker qui en a besoin initialise et ferme son propre navigateur
(Playwright sync_api est strictement lié au thread qui l'a démarré).
"""

import logging
import os
import threading

from playwright.sync_api import Browser, Page, sync_playwright

from utils import random_user_agent

logger = logging.getLogger("job_scraper.browser")

_STEALTH_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
window.chrome = {runtime: {}};
"""

_COOKIE_SELECTORS = [
    "button#onetrust-accept-btn-handler",
    "[data-testid='cookie-policy-dialog-accept-button']",
    "button.didomi-components-button--color-highlight",
    "button:has-text('Tout accepter')",
    "button:has-text('Accepter tout')",
    "button:has-text('Accepter')",
    "button:has-text('Accept all')",
    "button:has-text(\"J'accepte\")",
    "button:has-text('OK')",
    "#tarteaucitronPersonalize2",
]

_tls = threading.local()
_BROWSER_SEM = threading.Semaphore(3)


def _ensure_browser() -> Browser:
    """Lance Chromium une seule fois par thread (lazy init, max 3 simultanés)."""
    if getattr(_tls, "browser", None) is None:
        if not _BROWSER_SEM.acquire(timeout=12.0):
            raise TimeoutError("Playwright browser pool busy")
        _tls.has_sem = True
        logger.info("[PID %d TID %d] Lancement de Chromium (headless)…", os.getpid(), threading.get_ident())
        try:
            _tls.pw = sync_playwright().start()
            _tls.browser = _tls.pw.chromium.launch(
                headless=True,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
            )
        except Exception:
            if getattr(_tls, "has_sem", False):
                _BROWSER_SEM.release()
                _tls.has_sem = False
            raise
    return _tls.browser


def new_page(locale: str = "fr-FR") -> Page:
    """Crée une page dans un nouveau contexte isolé (UA aléatoire + stealth)."""
    browser = _ensure_browser()
    context = browser.new_context(
        user_agent=random_user_agent(),
        locale=locale,
        viewport={"width": 1920, "height": 1080},
        java_script_enabled=True,
    )
    context.add_init_script(_STEALTH_SCRIPT)
    return context.new_page()


def dismiss_cookies(page: Page) -> None:
    """Tente de fermer les bannières cookies courantes."""
    for sel in _COOKIE_SELECTORS:
        try:
            btn = page.query_selector(sel)
            if btn and btn.is_visible():
                btn.click()
                page.wait_for_timeout(400)
                return
        except Exception:
            pass


def close_browser() -> None:
    """Ferme le navigateur Playwright du thread courant."""
    browser = getattr(_tls, "browser", None)
    pw = getattr(_tls, "pw", None)
    if browser is not None:
        try:
            browser.close()
        except Exception:
            pass
        _tls.browser = None
    if pw is not None:
        try:
            pw.stop()
        except Exception:
            pass
        _tls.pw = None
    if getattr(_tls, "has_sem", False):
        _BROWSER_SEM.release()
        _tls.has_sem = False
