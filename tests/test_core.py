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
    assert "Marko" in mail.OUTBOX[-1]["body"]

    # Link is single-use: second answer is rejected and changes nothing.
    r2 = _confirm(client, token, {"action": "yes", "amount": "300 EUR",
                                  "account": ACCOUNT, "confirm": "1"})
    assert r2.status_code == 409
    assert len(mail.OUTBOX) == 2
    with db.connect() as conn:
        assert conn.execute("SELECT status FROM verification").fetchone()[0] == "no"
    assert client.get(f"/confirm/{token}").status_code == 409


# ------------------------------------------------------------------ core flow: YES

def test_yes_needs_amount_account_and_tick(client):
    fam = _seed()
    ingest(client, fam["baka"], SCAM)
    token = token_from_last_mail()

    r = _confirm(client, token, {"action": "yes", "amount": "300 EUR", "account": ACCOUNT})
    assert r.status_code == 400
    with db.connect() as conn:
        assert conn.execute("SELECT status FROM verification").fetchone()[0] == "pending"

    r = _confirm(client, token, {"action": "yes", "confirm": "1"})
    assert r.status_code == 400
    with db.connect() as conn:
        assert conn.execute("SELECT status FROM verification").fetchone()[0] == "pending"

    r = _confirm(client, token, {"action": "yes", "amount": "300 EUR",
                                 "account": ACCOUNT, "confirm": "1"})
    assert r.status_code == 200
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM verification").fetchone()
        assert row["status"] == "yes"
        assert row["answer_amount"] == "300 EUR"
        assert row["answer_account"] == ACCOUNT
        # Confirmed is not vaccinated.
        assert conn.execute("SELECT COUNT(*) FROM vaccine").fetchone()[0] == 0
    assert mail.OUTBOX[-1]["to"] == fam["baka"]
    assert "Marko je potvrdio ovaj zahtev: 300 EUR na račun " + ACCOUNT in mail.OUTBOX[-1]["body"]
    assert "Bezbedno" not in mail.OUTBOX[-1]["body"]


def test_yes_without_extracted_amount_requires_member_to_fill_it(client):
    fam = _seed()
    ingest(client, fam["baka"], "Bako, ja sam Marko, hitno mi treba novac.")
    token = token_from_last_mail()
    page = client.get(f"/confirm/{token}")
    assert page.status_code == 200
    assert "Marko" in page.text

    r = _confirm(client, token, {"action": "yes", "confirm": "1"})
    assert r.status_code == 400

    r = _confirm(client, token, {"action": "yes", "amount": "300 EUR",
                                 "account": ACCOUNT, "confirm": "1"})
    assert r.status_code == 200
    assert "Marko je potvrdio ovaj zahtev: 300 EUR" in mail.OUTBOX[-1]["body"]


# ------------------------------------------------------------------ timeout / fallback

def test_timeout_asks_next_member_then_fallback(client):
    fam = _seed()
    ingest(client, fam["baka"], SCAM)
    old_token = token_from_last_mail()
    assert mail.OUTBOX[-1]["to"] == fam["marko"]

    with db.connect() as conn:
        conn.execute(
            "UPDATE verification SET ask_expires_at = ?",
            ("2000-01-01T00:00:00+00:00",),
        )
        conn.commit()
        results = service.process_timeouts(conn)
        assert results == [{"verification_id": 1, "action": "asked_next", "member_id": fam["ids"]["Ana"]}]

    # Old link is dead after escalation.
    assert client.get(f"/confirm/{old_token}").status_code == 410
    assert _confirm(client, old_token, {"action": "no"}).status_code == 410

    assert mail.OUTBOX[-1]["to"] == fam["ana"]
    new_token = token_from_last_mail()
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM verification").fetchone()
        assert row["status"] == "pending"
        assert row["asked_member_id"] == fam["ids"]["Ana"]

    # Ana also does not answer -> fallback to grandma, not "safe".
    with db.connect() as conn:
        conn.execute(
            "UPDATE verification SET ask_expires_at = ?",
            ("2000-01-01T00:00:00+00:00",),
        )
        conn.commit()
        results = service.process_timeouts(conn)
        assert results == [{"verification_id": 1, "action": "fallback"}]

    with db.connect() as conn:
