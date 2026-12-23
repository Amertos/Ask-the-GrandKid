"""Outgoing email: Agentboxd when configured, otherwise dev outbox/log.

Without AGENTBOXD_API_KEY + AGENTBOXD_INBOX_ID, messages stay in OUTBOX (used
by tests and local development). With them, each message is sent through the
Agentboxd API. A provider error is logged and recorded on the message; it never
raises, so a mail outage cannot break the confirmation flow.
"""
from __future__ import annotations

import logging

from . import agentboxd
from .config import settings

logger = logging.getLogger("askthegrandkid.mail")

OUTBOX: list[dict] = []


def send_email(to: str, subject: str, body: str, html: str | None = None) -> dict:
    msg = {"to": to, "subject": subject, "body": body, "html": html}
    if settings.agentboxd_send_configured:
        msg["provider"] = "agentboxd"
        try:
            result = agentboxd.send_message(to=to, subject=subject, text=body, html=html)
            if isinstance(result, dict):
                msg["provider_id"] = result.get("id")
                msg["provider_status"] = result.get("status")
        except Exception as exc:  # noqa: BLE001 - keep the flow alive when mail fails
            logger.exception("MAIL send failed to=%s subject=%s", to, subject)
            msg["error"] = str(exc)
    else:
        msg["provider"] = "outbox"
    OUTBOX.append(msg)
    logger.info("MAIL to=%s subject=%s provider=%s", to, subject, msg["provider"])
    return msg
