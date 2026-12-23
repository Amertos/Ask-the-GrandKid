"""Agentboxd integration: signed inbound webhooks and outbound email API.

Docs: https://agentboxd.com/docs/webhooks and https://agentboxd.com/docs/api

Inbound deliveries are signed with
    X-Mailroom-Signature = hex(HMAC-SHA256(secret, "<timestamp>.<raw body>"))
where timestamp is X-Mailroom-Timestamp (unix seconds). Always verify against
the raw body, before parsing JSON.
"""
from __future__ import annotations

import hashlib
import hmac
import html as html_lib
import re
import time
import uuid
from email.utils import parseaddr
from urllib.parse import quote

import httpx

from .config import settings

MAIL_EVENTS = frozenset({"message.received", "message.enriched", "message.released"})
# Labels that mean: sender failed authentication, bounce report, or Auto-Submitted copy.
SKIP_LABELS = frozenset({"spf-fail", "dmarc-fail", "bounce-report", "auto-forwarded"})

_TAG_RE = re.compile(r"<[^>]+>")
_BLOCK_END_RE = re.compile(r"(?i)</(?:p|div|tr|li|h[1-6]|blockquote)>|<br\s*/?>")
_HIDDEN_RE = re.compile(r"(?is)<(script|style)[^>]*>.*?</\1>")


class AgentboxdError(RuntimeError):
    """Raised when an Agentboxd API call fails."""


# ------------------------------------------------------------------ inbound

def verify_webhook(signature: str | None, timestamp: str | None, raw_body: bytes,
                   secret: str, *, tolerance_seconds: int = 300,
                   now: float | None = None) -> bool:
    """Check the webhook HMAC signature against the raw body. Never raises."""
    try:
        if not secret or not signature or not timestamp:
            return False
        ts = str(timestamp).strip()
        if not ts.isdigit():
            return False
        current = time.time() if now is None else now
        if abs(current - int(ts)) > tolerance_seconds:
            return False
        expected = hmac.new(
            secret.encode("utf-8"),
            f"{ts}.".encode("utf-8") + raw_body,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, str(signature).strip().lower())
    except Exception:  # noqa: BLE001 - malformed input must never crash the route
        return False


def html_to_text(value: str) -> str:
    """Small HTML-to-text fallback for emails that have no plain-text part."""
    text = _HIDDEN_RE.sub(" ", value or "")
    text = _BLOCK_END_RE.sub("\n", text)
    text = _TAG_RE.sub(" ", text)
    return html_lib.unescape(text)


def parse_inbound_event(event: dict) -> dict | None:
    """Turn a signed Agentboxd event into inbound fields, or None to ignore it.

    Ignored: other event types, withheld (unscreened/held) content, auto-replies,
    bounces, spoofed senders (SPF/DMARC fail), agent-to-agent mail, and events
    without a message id (we need the id to handle a message only once).
    """
    if not isinstance(event, dict) or event.get("type") not in MAIL_EVENTS:
        return None
    data = event.get("data")
