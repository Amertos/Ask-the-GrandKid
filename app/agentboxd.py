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
    if not isinstance(data, dict):
        return None
    message = data.get("message")
    if not isinstance(message, dict):
        return None
    if message.get("withheld"):
        return None
    if message.get("auto_reply") is True:
        return None
    if message.get("channel") == "agent":
        return None
    labels = message.get("labels") or []
    if isinstance(labels, list) and any(lbl in SKIP_LABELS for lbl in labels):
        return None

    message_id = str(message.get("id") or event.get("id") or "").strip()
    if not message_id:
        return None
    _display_name, from_email = parseaddr(str(message.get("from") or ""))
    from_email = (from_email or "").strip().lower()
    if "@" not in from_email:
        return None

    text = message.get("text") or ""
    if not str(text).strip():
        text = message.get("extracted_text") or ""
    if not str(text).strip() and message.get("html"):
        text = html_to_text(str(message.get("html")))
    attachments = message.get("attachments") or []
    if not isinstance(attachments, list):
        attachments = []

    return {
        "type": event.get("type"),
        "message_id": message_id,
        "from_email": from_email,
        "subject": str(message.get("subject") or ""),
        "text": str(text).strip(),
        "attachments": attachments,
    }


# ------------------------------------------------------------------ outbound

def _client() -> httpx.Client:
    return httpx.Client(timeout=settings.agentboxd_timeout_seconds)


def _error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except Exception:  # noqa: BLE001
        return (response.text or "").strip()[:300]
    error = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(error, dict):
        code = error.get("code") or "error"
        message = error.get("message") or ""
        return f"{code}: {message}".strip(": ")
    return str(payload)[:300]


def _post(path: str, payload: dict, *, idempotency_key: str | None = None) -> dict:
    if not settings.agentboxd_api_key:
        raise AgentboxdError("AGENTBOXD_API_KEY is not set")
    headers = {"Authorization": f"Bearer {settings.agentboxd_api_key}"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    url = f"{settings.agentboxd_base_url}{path}"
    with _client() as client:
        response = client.post(url, json=payload, headers=headers)
    if response.status_code >= 400:
        raise AgentboxdError(f"Agentboxd {response.status_code}: {_error_detail(response)}")
    try:
        return response.json()
    except Exception as exc:  # noqa: BLE001
        raise AgentboxdError("Agentboxd returned a non-JSON response") from exc


def send_message(to: str, subject: str, text: str, html: str | None = None) -> dict:
    """Send one email from the configured Agentboxd inbox. Raises AgentboxdError."""
    if not settings.agentboxd_inbox_id:
        raise AgentboxdError("AGENTBOXD_INBOX_ID is not set")
    payload: dict = {"to": to, "subject": subject, "text": text}
    if html:
        payload["html"] = html
    inbox = quote(settings.agentboxd_inbox_id, safe="")
    return _post(
        f"/v1/inboxes/{inbox}/messages/send",
        payload,
        idempotency_key=uuid.uuid4().hex,
    )


def register_webhook(url: str, *, secret: str | None = None) -> dict:
    """Register our inbound webhook with Agentboxd. Needs webhooks:manage."""
    payload: dict = {
        "url": url,
        "events": ["message.received", "message.enriched", "message.released"],
        "payload": "full",
    }
    if settings.agentboxd_inbox_id:
        payload["inbox_ids"] = [settings.agentboxd_inbox_id]
    if secret:
        payload["secret"] = secret
    return _post("/v1/webhooks", payload)
