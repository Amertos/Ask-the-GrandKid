"""Core flow: forward -> identify claimed person -> ask real member -> DA/NE/timeout."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import agentboxd, db, extract, mail
from .config import settings
from .security import hash_token, hmac_identifier, new_token

IGNORED_TEXT = "Ako ti je neko pisao tražeći novac, prosledi mi tu poruku."
CLARIFY_TEXT = "Na koga misliš da liči? Odgovori samo imenom, npr. „Marko“."
RATE_LIMIT_TEXT = "Poslala si previše poruka u kratkom roku. Pokušaj kasnije."
VACCINE_WARNING_TEXT = "Upozorenje: ovaj račun ili broj je već prijavljen kao prevara. Ne šalji novac."


# ---------------------------------------------------------------- time helpers

def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _accusative(name: str, gender: str = "m") -> str:
    """Simple Serbian accusative for names: Marko -> Marka, Ana -> Anu."""
    name = (name or "").strip()
    if not name:
        return name
    if name.endswith("a"):
        return name[:-1] + "u"
    if (gender or "m") == "f":
        return name
    if name.endswith("o"):
        return name[:-1] + "a"
    if name.endswith("e"):
        return name[:-1] + "a"
    return name + "a"


# ---------------------------------------------------------------- lookups

def find_sender(conn, email: str):
    return conn.execute(
        "SELECT * FROM member WHERE lower(email) = lower(?) "
        "AND active = 1 AND verified_at IS NOT NULL LIMIT 1",
        ((email or "").strip(),),
    ).fetchone()


def get_member(conn, member_id):
    if not member_id:
        return None
    return conn.execute("SELECT * FROM member WHERE id = ?", (member_id,)).fetchone()


def family_members(conn, family_id):
    return conn.execute(
        "SELECT * FROM member WHERE family_id = ? AND active = 1 "
        "AND verified_at IS NOT NULL ORDER BY ask_order, id",
        (family_id,),
    ).fetchall()


# ---------------------------------------------------------------- vaccine

def vaccine_match(conn, family_id, hmac_account, hmac_phone) -> bool:
    checks = [("account", hmac_account), ("phone", hmac_phone)]
    for kind, value in checks:
        if not value:
            continue
        row = conn.execute(
            "SELECT 1 FROM vaccine WHERE kind = ? AND hmac_value = ? "
            "AND family_id != ? LIMIT 1",
            (kind, value, family_id),
        ).fetchone()
        if row:
            return True
    return False


def add_to_vaccine(conn, ver, now: datetime) -> None:
    items = (
        ("account", ver["hmac_account"]),
        ("phone", ver["hmac_phone"]),
