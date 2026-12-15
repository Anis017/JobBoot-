"""
Utilitaires partagés : logging avec rotation, retry avec backoff, rotation User-Agent,
délais anti-bot et helpers de nettoyage de texte / URLs.
"""

import ipaddress
import logging
import os
import random
import re
import socket
import time
from functools import wraps
from logging.handlers import RotatingFileHandler
from typing import Any, Callable
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from fake_useragent import UserAgent
from unidecode import unidecode

# ---------------------------------------------------------------------------
# Constantes partagées
# ---------------------------------------------------------------------------

REQUEST_TIMEOUT = 15  # secondes
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------
# Logging structuré
# ---------------------------------------------------------------------------

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s"
LOG_DATE_FMT = "%Y-%m-%d %H:%M:%S"


def setup_logging(log_file: str | None = None) -> logging.Logger:
    """Configure le logging : INFO en console, DEBUG dans un fichier avec rotation."""
    logger = logging.getLogger("job_scraper")
    logger.setLevel(logging.DEBUG)

    if logger.handlers:
        return logger

    target_log = log_file or os.path.join(BASE_DIR, "scraper.log")
    if not os.path.isabs(target_log):
        target_log = os.path.join(BASE_DIR, target_log)

    console = logging.StreamHandler()
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FMT))

    file_handler = RotatingFileHandler(
        target_log,
        maxBytes=2_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FMT))

    logger.addHandler(console)
    logger.addHandler(file_handler)
    return logger


# ---------------------------------------------------------------------------
# Retry avec backoff exponentiel
# ---------------------------------------------------------------------------

def retry(max_attempts: int = 3, base_delay: float = 2.0):
    """Décorateur : réessaie `max_attempts` fois avec backoff exponentiel."""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            logger = logging.getLogger("job_scraper.retry")
            last_exc: Exception | None = None
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as exc:
                    last_exc = exc
                    if attempt == max_attempts:
                        break
                    delay = base_delay * (2 ** (attempt - 1)) + random.uniform(0, 1)
                    logger.warning(
                        "%s — tentative %d/%d échouée (%s). "
                        "Nouvel essai dans %.1fs…",
                        func.__name__, attempt, max_attempts, exc, delay,
                    )
                    time.sleep(delay)
            logger.error(
                "%s — toutes les tentatives échouées (%s).", func.__name__, last_exc
            )
            raise last_exc  # type: ignore[misc]
        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# User-Agent aléatoire
# ---------------------------------------------------------------------------

_ua = UserAgent(
    fallback=(
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    )
)


def random_user_agent() -> str:
    """Retourne un User-Agent réaliste aléatoire."""
    return _ua.random


def default_headers() -> dict[str, str]:
    """Headers HTTP par défaut avec UA aléatoire."""
    return {
        "User-Agent": random_user_agent(),
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.5",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }


# ---------------------------------------------------------------------------
# Délai anti-bot
# ---------------------------------------------------------------------------

def polite_delay(min_sec: float = 1.0, max_sec: float = 3.0) -> None:
    """Pause aléatoire pour respecter les serveurs."""
    time.sleep(random.uniform(min_sec, max_sec))


# ---------------------------------------------------------------------------
# Nettoyage de texte & URLs
# ---------------------------------------------------------------------------

_TRACKING_PARAMS = {
    "refid",
    "trackingid",
    "position",
    "pagenum",
    "trk",
    "trkinfo",
    "currentjobid",
    "alternatechannel",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "gclid",
    "fbclid",
}


def normalize(text: str) -> str:
    """Minuscule + suppression des accents + espaces normalisés."""
    cleaned = " ".join((text or "").split())
    return unidecode(cleaned).lower().strip()


def normalize_title_for_dedup(title: str) -> str:
    """Normalise un intitulé de poste en retirant les mentions (H/F), (F/H), etc."""
    norm = normalize(title)
    norm = re.sub(r"\(\s*[hfmx](?:\s*/\s*[hfmx]){1,2}\s*\)", " ", norm)
    norm = re.sub(r"\b[hfmx]\s*/\s*[hfmx](?:\s*/\s*[hfmx])?\b", " ", norm)
    norm = re.sub(r"[^a-z0-9]+", " ", norm)
    return " ".join(norm.split())


def canonicalize_url(url: str) -> str:
    """Supprime les paramètres de tracking volatiles (LinkedIn, UTM) d'une URL."""
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
        kept = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=False)
            if k.lower() not in _TRACKING_PARAMS
        ]
        clean_path = parsed.path.rstrip("/") or "/"
        return urlunparse(
            (
                parsed.scheme.lower(),
                parsed.netloc.lower(),
                clean_path,
                "",
                urlencode(kept),
                "",
            )
        )
    except Exception:
        return url.strip()


def truncate(text: str, max_len: int = 500) -> str:
    """Tronque un texte à `max_len` caractères avec « … »."""
    text = " ".join((text or "").split())
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


# ---------------------------------------------------------------------------
# Garde SSRF (miroir de backend/app/services/url_guard.py)
# ---------------------------------------------------------------------------

_ALLOWED_PORTS = {80, 443, 8080, 8443}
_BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".home", ".lan", ".corp")


def _ip_is_public(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def is_safe_public_url(url: str) -> bool:
    """True si l'URL est fetcheable publiquement (defense SSRF).

    Bloque : scheme != http/https, userinfo, ports non standards, hostnames
    locaux, IP litterales non publiques, domaines resolvant vers du prive.
    Un echec DNS laisse passer (le fetch echouera ensuite de toute facon).
    """
    if not url or not isinstance(url, str):
        return False
    try:
        parsed = urlparse(url.strip())
        if parsed.scheme not in ("http", "https"):
            return False
        if parsed.username or parsed.password:
            return False
        host = (parsed.hostname or "").strip().lower()
        if not host or host == "localhost" or host.endswith(_BLOCKED_HOST_SUFFIXES):
            return False
        try:
            port = parsed.port
        except ValueError:
            return False
        if port is not None and port not in _ALLOWED_PORTS:
            return False
        try:
            literal = str(ipaddress.ip_address(host))
            return _ip_is_public(literal)
        except ValueError:
            pass
        try:
            infos = socket.getaddrinfo(
                host, port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP
            )
        except (socket.gaierror, UnicodeError, OSError):
            return True
        return all(_ip_is_public(str(info[4][0])) for info in infos)
    except Exception:
        return False
