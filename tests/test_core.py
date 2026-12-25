import re

from app import db, mail, service
from app.config import settings
from app.security import hmac_identifier
from tests.conftest import ingest, seed_family, token_from_last_mail

SCAM = "Bako, ja sam Marko, hitno mi treba 300€ na račun 160-1234567890123-12. Ne govori mami."
ACCOUNT = "160-1234567890123-12"


def _seed():
    with db.connect() as conn:
        return seed_family(conn)


def _confirm(client, token, data):
    return client.post(f"/confirm/{token}", data=data)


# ------------------------------------------------------------------ basics

def test_health_and_pages(client):
    assert client.get("/health").json() == {"ok": True}
    for path in ("/", "/judge", "/privacy"):
        r = client.get(path)
        assert r.status_code == 200, path
    assert "Judge mode" in client.get("/judge").text
    assert "Confirm" in client.get("/confirm/not-a-real-token").text or \
        "not valid" in client.get("/confirm/not-a-real-token").text


def test_ingest_requires_webhook_secret(client):
    fam = _seed()
    body = {"from_email": fam["baka"], "text": SCAM}
    assert client.post("/ingest", json=body).status_code == 401
    r = client.post("/ingest", json=body, headers={"X-Webhook-Secret": "wrong"})
    assert r.status_code == 401
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM verification").fetchone()[0] == 0


def test_unknown_sender_is_ignored_silently(client):
    _seed()
    r = ingest(client, "stranger@example.com", SCAM)
    assert r.status_code == 200
    assert r.json()["status"] == "ignored_unknown_sender"
    assert mail.OUTBOX == []
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM verification").fetchone()[0] == 0


def test_not_money_message_gets_gentle_reply(client):
    fam = _seed()
    r = ingest(client, fam["baka"], "Kako si, bako te pozdravlja?")
    assert r.json()["status"] == "not_money_request"
    assert len(mail.OUTBOX) == 1
    assert "prosledi mi tu poruku" in mail.OUTBOX[0]["body"].lower()


# ------------------------------------------------------------------ core flow: NO

def test_flow_no_single_use_and_vaccine(client):
    fam = _seed()
    r = ingest(client, fam["baka"], SCAM)
    assert r.json()["status"] == "asked"

    # Only Marko is asked; grandma gets no verdict yet.
    assert len(mail.OUTBOX) == 1
    assert mail.OUTBOX[0]["to"] == fam["marko"]
    assert "Da li si ovo ti?" in mail.OUTBOX[0]["body"]
    assert "300 EUR" in mail.OUTBOX[0]["body"]
    assert ACCOUNT in mail.OUTBOX[0]["body"]
    token = token_from_last_mail()

    # Opening the link must not confirm anything.
    page = client.get(f"/confirm/{token}")
    assert page.status_code == 200
    assert "Is this you, Marko?" in page.text
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM verification").fetchone()
        assert row["status"] == "pending"
        assert row["used_at"] is None

    r = _confirm(client, token, {"action": "no"})
    assert r.status_code == 200
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM verification").fetchone()
        assert row["status"] == "no"
        assert row["used_at"] is not None
        vac = conn.execute("SELECT kind, hmac_value FROM vaccine").fetchall()
        kinds = {v["kind"] for v in vac}
        assert "account" in kinds
        values = " ".join(v["hmac_value"] for v in vac)
        assert ACCOUNT not in values
        assert hmac_identifier(ACCOUNT) in values

    assert len(mail.OUTBOX) == 2
    assert mail.OUTBOX[-1]["to"] == fam["baka"]
    assert mail.OUTBOX[-1]["body"].startswith("Ne šalji novac.")
