"""
Protection SSRF pour les URLs fetchees cote serveur (freshness, enrichissement).

Regle : seuls http/https publics sont autorises. Sont bloques :
- les schemes autres que http/https, les userinfo (credentials dans l'URL),
- les ports non standards (hors 80/443/8080/8443),
- les hostnames locaux (.local, .internal, .home, localhost),
- les IP litterales privees/loopback/link-local/reservees/multicast
  (incl. 169.254.169.254 = metadata cloud),
- les domaines qui resolvent vers une IP non publique.

Un echec DNS n'est PAS un blocage : la requete qui suivra echouera de toute
facon (fail-closed au moment du fetch). Cela preserve les tests hermetiques
et evite de casser des domaines lents a resoudre. Limite connue : une attaque
DNS-rebinding ultra-ciblee (TOCTOU entre resolution et connexion) n'est pas
coupee — la mitigation principale reste le blocage des resolutions positives
vers des IP privees + le re-controle de chaque redirection.
"""

import ipaddress
import socket
from urllib.parse import urlparse

_ALLOWED_PORTS = {80, 443, 8080, 8443}
_BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".home", ".lan", ".corp")
_BLOCKED_HOSTS = {"localhost"}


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


def _literal_ip(host: str) -> str | None:
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        return None


def validate_public_url(url: str) -> str:
    """Retourne l'URL normalisee si elle est fetcheable publiquement, sinon leve ValueError."""
    if not url or not isinstance(url, str):
        raise ValueError("URL vide")
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Scheme bloque: {parsed.scheme!r}")
    if parsed.username or parsed.password:
        raise ValueError("Credentials dans l'URL bloques")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ValueError("Host manquant")
    if host in _BLOCKED_HOSTS or host.endswith(_BLOCKED_HOST_SUFFIXES):
        raise ValueError(f"Host local bloque: {host}")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"Port invalide: {exc}") from exc
    if port is not None and port not in _ALLOWED_PORTS:
        raise ValueError(f"Port bloque: {port}")

    literal = _literal_ip(host)
    if literal:
        if not _ip_is_public(literal):
            raise ValueError(f"IP non publique bloquee: {literal}")
        return url.strip()

    # Resolution DNS : blocage uniquement sur preuve positive d'IP non publique.
    try:
        infos = socket.getaddrinfo(host, port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError, OSError):
        return url.strip()
    for info in infos:
        sockaddr = info[4]
        ip_str = str(sockaddr[0])
        if not _ip_is_public(ip_str):
            raise ValueError(f"Host {host} resout vers une IP non publique: {ip_str}")
    return url.strip()


def is_safe_public_url(url: str) -> bool:
    try:
        validate_public_url(url)
        return True
    except ValueError:
        return False
