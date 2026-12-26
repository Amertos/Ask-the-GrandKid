"""Shared test setup. Must set env before importing the app."""
import os
import pathlib
import tempfile

_TMP = pathlib.Path(tempfile.mkdtemp(prefix="atg-test-"))
os.environ["APP_ENV"] = "test"
os.environ["APP_DB_PATH"] = str(_TMP / "test.db")
os.environ["APP_SECRET_KEY"] = "test-secret-key"
os.environ["WEBHOOK_SECRET"] = "test-webhook-secret"
os.environ["APP_BASE_URL"] = "http://testserver"
os.environ["RUN_JOBS"] = "0"
os.environ["TOKEN_TTL_HOURS"] = "24"
os.environ["ASK_TIMEOUT_MINUTES"] = "15"
os.environ["RETENTION_DAYS"] = "7"
os.environ["RATE_LIMIT_PER_HOUR"] = "10"
# Tests must never use the real Agentboxd credentials from a local .env.
os.environ["AGENTBOXD_API_KEY"] = ""
os.environ["AGENTBOXD_INBOX_ID"] = ""
os.environ["AGENTBOXD_WEBHOOK_SECRET"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import db, families, mail  # noqa: E402
from app.main import app  # noqa: E402
from app.service import iso, utcnow  # noqa: E402

WEBHOOK_HEADERS = {"X-Webhook-Secret": "test-webhook-secret"}


@pytest.fixture(autouse=True)
def clean_db():
    db.init_db()
    with db.connect() as conn:
        for table in ("verification_ask", "verification", "vaccine", "member",
                      "family", "processed_message"):
            conn.execute(f"DELETE FROM {table}")
        conn.execute("DELETE FROM sqlite_sequence")
        conn.commit()
    mail.OUTBOX.clear()
    families._ATTEMPTS.clear()
    yield


@pytest.fixture
def client():
    return TestClient(app)


def seed_family(conn, family_name="Porodica Jovanović", email_suffix="example.com"):
    now = iso(utcnow())
    cur = conn.execute(
        "INSERT INTO family (name, language, consent_at, created_at) VALUES (?, 'sr', ?, ?)",
        (family_name, now, now),
    )
    family_id = cur.lastrowid
    members = [
        ("Milica", "baka", "f", f"baka@{email_suffix}", "0601112223", 0),
        ("Marko", "unuk", "m", f"marko@{email_suffix}", "0601234567", 1),
        ("Ana", "unuka", "f", f"ana@{email_suffix}", "0609876543", 2),
    ]
    ids = {}
    for name, role, gender, email, phone, ask_order in members:
        c = conn.execute(
            "INSERT INTO member (family_id, name, role, gender, email, phone, ask_order, "
            "verified_at, active) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)",
            (family_id, name, role, gender, email, phone, ask_order, now),
        )
        ids[name] = c.lastrowid
    conn.commit()
    return {"family_id": family_id, "ids": ids,
            "emails": {name: f"{name.lower()}@{email_suffix}" for name in ids},
            "baka": f"baka@{email_suffix}", "marko": f"marko@{email_suffix}",
            "ana": f"ana@{email_suffix}"}


def ingest(client, from_email, text, headers=None):
    return client.post(
        "/ingest",
        json={"from_email": from_email, "subject": "Prosledjena poruka", "text": text},
        headers=WEBHOOK_HEADERS if headers is None else headers,
    )


def token_from_last_mail():
    import re
    body = mail.OUTBOX[-1]["body"]
    match = re.search(r"http://testserver/confirm/([A-Za-z0-9_\-]+)", body)
    assert match, f"no confirm link in: {body}"
    return match.group(1)
