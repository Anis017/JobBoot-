"""TOTP (RFC 6238) sans dependance externe : secret base32, HMAC-SHA1, fenetre +-1 pas."""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote


def generate_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _decode_secret(secret: str) -> bytes:
    cleaned = "".join(secret.split()).upper()
    padding = "=" * (-len(cleaned) % 8)
    return base64.b32decode(cleaned + padding)


def _code_at(secret: str, counter: int) -> str:
    key = _decode_secret(secret)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{binary % 1_000_000:06d}"


def current_counter(now: float | None = None) -> int:
    return int((now or time.time()) // 30)


def current_code(secret: str, now: float | None = None) -> str:
    return _code_at(secret, current_counter(now))


def verify_code(secret: str, code: str, last_counter: int = 0, window: int = 1) -> int | None:
    """Retourne le compteur correspondant si le code est valide (et pas deja rejoue), sinon None."""
    cleaned = "".join(str(code or "").split())
    if not cleaned.isdigit() or len(cleaned) != 6 or not secret:
        return None
    counter = current_counter()
    for candidate in range(counter - window, counter + window + 1):
        if candidate <= (last_counter or 0):
            continue
        try:
            expected = _code_at(secret, candidate)
        except Exception:
            return None
        if hmac.compare_digest(expected, cleaned):
            return candidate
    return None


def otpauth_url(secret: str, account: str, issuer: str = "JobBoot") -> str:
    label = f"{issuer}:{account}"
    return (
        f"otpauth://totp/{quote(label)}?secret={quote(secret)}"
        f"&issuer={quote(issuer)}&digits=6&period=30&algorithm=SHA1"
    )


def generate_backup_codes(count: int = 8) -> list[str]:
    codes = []
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(count):
        raw = "".join(secrets.choice(alphabet) for _ in range(8))
        codes.append(f"{raw[:4]}-{raw[4:]}")
    return codes


def hash_backup_code(code: str) -> str:
    normalized = "".join(str(code or "").split()).replace("-", "").upper()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def consume_backup_code(code: str, hashes: list) -> list[str] | None:
    """Si le code correspond a un hash stocke, retourne la liste sans ce hash (usage unique)."""
    digest = hash_backup_code(code)
    remaining = [h for h in (hashes or []) if not hmac.compare_digest(str(h), digest)]
    if len(remaining) == len(hashes or []):
        return None
    return remaining
