import hashlib
import hmac
import json
import time
import uuid

import httpx
import pytest

from app import agentboxd, db, mail
from app.config import settings
from tests.conftest import seed_family, token_from_last_mail

SCAM = "Bako, ja sam Marko, hitno mi treba 300€ na račun 160-1234567890123-12. Ne govori mami."
SECRET = "test-agentboxd-webhook-secret"


@pytest.fixture(autouse=True)
def agentboxd_settings(monkeypatch):
    """Every test verifies signatures with a known secret and never sends real mail."""
    monkeypatch.setattr(settings, "agentboxd_webhook_secret", SECRET)
    monkeypatch.setattr(settings, "agentboxd_api_key", "")
    monkeypatch.setattr(settings, "agentboxd_inbox_id", "")


def _seed():
    with db.connect() as conn:
        return seed_family(conn)


def _event(family=None, *, message_id=None, event_type="message.received", text=SCAM,
           from_addr=None, labels=None):
    fam = family or {"baka": "baka@example.com"}
    return {
        "id": str(uuid.uuid4()),
        "type": event_type,
        "created_at": "2026-12-25T12:00:00.000Z",
        "data": {
            "inbox": {"id": "inbox-1", "address": "agent@homingbox.net"},
            "thread_id": "thread-1",
            "message": {
                "id": message_id or str(uuid.uuid4()),
                "from": from_addr if from_addr is not None else f"Milica Jovanović <{fam['baka']}>",
                "to": ["agent@homingbox.net"],
                "subject": "Prosledjena poruka",
                "text": text,
                "labels": labels or [],
                "attachments": [],
                "auto_reply": False,
                "channel": "email",
                "type": "message",
            },
        },
    }


def _sign(secret, timestamp, body):
    return hmac.new(
        secret.encode("utf-8"),
        f"{timestamp}.".encode("utf-8") + body,
        hashlib.sha256,
    ).hexdigest()


def _post_event(client, event, *, secret=SECRET, ts=None, signature=None, raw=None):
    body = raw if raw is not None else json.dumps(event, ensure_ascii=False).encode("utf-8")
    ts_value = str(int(time.time()) if ts is None else ts)
    if signature is None:
        signature = _sign(secret, ts_value, body)
    headers = {
        "Content-Type": "application/json",
        "X-Mailroom-Timestamp": ts_value,
        "X-Mailroom-Signature": signature,
    }
    return client.post("/hooks/agentboxd", content=body, headers=headers)


def _mock_agentboxd(monkeypatch, handler):
    requests = []

    def wrapped(request):
        requests.append(request)
        return handler(request)

    monkeypatch.setattr(
        agentboxd, "_client",
        lambda: httpx.Client(transport=httpx.MockTransport(wrapped)),
    )
    return requests

