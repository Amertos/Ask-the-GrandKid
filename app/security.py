"""HMAC fingerprints, one-time tokens and webhook secret checks."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets

from .config import settings

# 🥚 Trust no one. (The X-Files)


def normalize_identifier(value: str) -> str:
    """Normalize an account number or phone: uppercase alphanumerics only."""
    return re.sub(r"[^0-9A-Za-z]", "", value or "").upper()


def hmac_identifier(value: str) -> str:
    """Return keyed HMAC-SHA256 fingerprint. Raw value is never stored in vaccine."""
    normalized = normalize_identifier(value)
    return hmac.new(
        settings.secret_key.encode("utf-8"),
        normalized.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def webhook_secret_ok(provided: str) -> bool:
    if not settings.webhook_secret or settings.webhook_secret_is_weak and settings.env == "prod":
        return False
    return hmac.compare_digest(provided or "", settings.webhook_secret)
