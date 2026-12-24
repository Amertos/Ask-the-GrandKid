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

from app import db, mail  # noqa: E402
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
