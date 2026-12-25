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


# ------------------------------------------------------------------ inbound signature

def test_webhook_signature_is_required(client):
    _seed()
    event = _event()
    assert _post_event(client, event, signature="0" * 64).status_code == 401
    assert _post_event(client, event, secret="wrong-secret").status_code == 401
    assert _post_event(client, event, ts=int(time.time()) - 301).status_code == 401
    assert client.post("/hooks/agentboxd", json=event).status_code == 401
    assert mail.OUTBOX == []
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM verification").fetchone()[0] == 0


def test_webhook_not_configured_returns_503(client, monkeypatch):
    monkeypatch.setattr(settings, "agentboxd_webhook_secret", "")
    assert _post_event(client, _event()).status_code == 503


# ------------------------------------------------------------------ inbound flow

def test_webhook_asks_member_and_handles_message_once(client):
    fam = _seed()
    event = _event(fam, message_id="msg-1", from_addr=f"Milica <{fam['baka'].upper()}>")
    r = _post_event(client, event)
    assert r.status_code == 200
    assert r.json()["status"] == "asked"

    assert len(mail.OUTBOX) == 1
    assert mail.OUTBOX[0]["to"] == fam["marko"]
    assert "Da li si ovo ti?" in mail.OUTBOX[0]["body"]
    token = token_from_last_mail()

    # Same message delivered again as message.enriched -> must not ask twice.
    r2 = _post_event(client, _event(fam, message_id="msg-1", event_type="message.enriched"))
    assert r2.json()["status"] == "duplicate"
    assert len(mail.OUTBOX) == 1
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM verification").fetchone()[0] == 1

    # Marko presses No; grandma gets the answer.
    r3 = client.post(f"/confirm/{token}", data={"action": "no"})
    assert r3.status_code == 200
    assert mail.OUTBOX[-1]["to"] == fam["baka"]
    assert mail.OUTBOX[-1]["body"].startswith("Ne šalji novac.")


def test_withheld_message_is_handled_when_released(client):
    fam = _seed()
    withheld = _event(fam, message_id="msg-2")
    withheld["data"]["message"]["withheld"] = {"state": "held"}
    withheld["data"]["message"]["text"] = ""
    assert _post_event(client, withheld).json()["status"] == "ignored"
    assert mail.OUTBOX == []

    released = _event(fam, message_id="msg-2", event_type="message.released")
    assert _post_event(client, released).json()["status"] == "asked"
    assert len(mail.OUTBOX) == 1


@pytest.mark.parametrize("mutate", [
    lambda e: e.update(type="message.sent"),
    lambda e: e["data"]["message"].update(withheld={"state": "pending"}),
    lambda e: e["data"]["message"].update(auto_reply=True),
    lambda e: e["data"]["message"].update(labels=["spf-fail"]),
    lambda e: e["data"]["message"].update(labels=["dmarc-fail"]),
    lambda e: e["data"]["message"].update(labels=["bounce-report"]),
    lambda e: e["data"]["message"].update(channel="agent"),
    lambda e: e["data"]["message"].update({"from": "no email here"}),
])
def test_events_we_must_ignore(client, mutate):
    _seed()
    event = _event()
    mutate(event)
    r = _post_event(client, event)
    assert r.status_code == 200
    assert r.json()["status"] == "ignored"
    assert mail.OUTBOX == []
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM verification").fetchone()[0] == 0


def test_webhook_unknown_sender_is_ignored_silently(client):
    _seed()
    r = _post_event(client, _event(from_addr="stranger@example.com"))
    assert r.json()["status"] == "ignored_unknown_sender"
    assert mail.OUTBOX == []


def test_webhook_uses_html_when_text_is_empty(client):
    fam = _seed()
    event = _event(fam, text="")
    event["data"]["message"]["html"] = (
        "<p>Bako, ja sam Marko, hitno mi treba 300&euro; "
        "na račun 160-1234567890123-12.</p>"
    )
    r = _post_event(client, event)
    assert r.json()["status"] == "asked"
    assert mail.OUTBOX[0]["to"] == fam["marko"]


# ------------------------------------------------------------------ outbound

def test_send_email_uses_agentboxd_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "agentboxd_api_key", "mr_test_key")
    monkeypatch.setattr(settings, "agentboxd_inbox_id", "inbox-1")
    requests = _mock_agentboxd(
        monkeypatch,
        lambda req: httpx.Response(202, json={"id": "out-1", "status": "queued"}),
    )
    msg = mail.send_email("marko@example.com", "Da li si ovo ti?", "Body text")

    assert msg["provider"] == "agentboxd"
    assert msg["provider_id"] == "out-1"
    assert msg["provider_status"] == "queued"
    assert "error" not in msg
    assert len(requests) == 1
    req = requests[0]
    assert str(req.url) == "https://api.agentboxd.com/v1/inboxes/inbox-1/messages/send"
    assert req.headers["authorization"] == "Bearer mr_test_key"
    assert req.headers["idempotency-key"]
    assert json.loads(req.content) == {
        "to": "marko@example.com",
        "subject": "Da li si ovo ti?",
        "text": "Body text",
    }


def test_send_email_records_provider_error_without_raising(monkeypatch):
    monkeypatch.setattr(settings, "agentboxd_api_key", "mr_test_key")
    monkeypatch.setattr(settings, "agentboxd_inbox_id", "inbox-1")
    _mock_agentboxd(
        monkeypatch,
        lambda req: httpx.Response(422, json={
            "error": {"code": "recipient_suppressed", "message": "Recipient suppressed"}
        }),
    )
    msg = mail.send_email("marko@example.com", "Subject", "Body")
    assert msg["provider"] == "agentboxd"
    assert "recipient_suppressed" in msg["error"]
    assert msg["body"] == "Body"
    assert mail.OUTBOX[-1] is msg


def test_send_email_without_key_uses_dev_outbox():
    msg = mail.send_email("marko@example.com", "Subject", "Body")
    assert msg["provider"] == "outbox"
    assert "error" not in msg


def test_register_webhook_sends_expected_payload(monkeypatch):
    monkeypatch.setattr(settings, "agentboxd_api_key", "mr_test_key")
    monkeypatch.setattr(settings, "agentboxd_inbox_id", "inbox-1")
    requests = _mock_agentboxd(monkeypatch, lambda req: httpx.Response(201, json={"id": "wh-1"}))
    result = agentboxd.register_webhook("https://ask.example/hooks/agentboxd", secret="s3cret")
    assert result == {"id": "wh-1"}
    req = requests[0]
    assert str(req.url) == "https://api.agentboxd.com/v1/webhooks"
    assert req.headers["authorization"] == "Bearer mr_test_key"
    assert json.loads(req.content) == {
        "url": "https://ask.example/hooks/agentboxd",
        "events": ["message.received", "message.enriched", "message.released"],
        "payload": "full",
        "inbox_ids": ["inbox-1"],
        "secret": "s3cret",
    }
