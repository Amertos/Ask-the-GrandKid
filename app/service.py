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
        ("message", ver["hmac_message"]),
    )
    for kind, value in items:
        if value:
            conn.execute(
                "INSERT OR IGNORE INTO vaccine (family_id, kind, hmac_value, created_at) "
                "VALUES (?, ?, ?, ?)",
                (ver["family_id"], kind, value, iso(now)),
            )


# ---------------------------------------------------------------- asking

def _send_ask_email(ver, target, token: str) -> None:
    link = f"{settings.base_url}/confirm/{token}"
    lines = [
        f"Zdravo {target['name']},",
        "",
        "Baka je dobila poruku koja tvrdi da je od tebe. Da li si ovo ti?",
        "",
        "Poruka:",
        f"\"{ver['message_text']}\"",
        "",
    ]
    if ver["amount"]:
        lines.append(f"Iznos: {ver['amount']}")
    if ver["account"]:
        lines.append(f"Račun: {ver['account']}")
    lines += [
        "",
        f"Otvori link i klikni DA ili NE. Link važi {settings.token_ttl_hours} sata i može samo jednom:",
        link,
        "",
        "Ako nisi siguran, klikni NE.",
    ]
    mail.send_email(target["email"], "Da li si ovo ti? Provera poruke", "\n".join(lines))


def _start_ask(conn, ver, target, now: datetime | None = None) -> dict:
    now = now or utcnow()
    token = new_token()
    conn.execute(
        "UPDATE verification SET status = 'pending', token_hash = ?, "
        "token_expires_at = ?, asked_member_id = ?, ask_order = ?, ask_expires_at = ?, "
        "answer_amount = NULL, answer_account = NULL, used_at = NULL WHERE id = ?",
        (
            hash_token(token),
            iso(now + timedelta(hours=settings.token_ttl_hours)),
            target["id"],
            target["ask_order"],
            iso(now + timedelta(minutes=settings.ask_timeout_minutes)),
            ver["id"],
        ),
    )
    conn.execute(
        "INSERT OR IGNORE INTO verification_ask (verification_id, member_id, asked_at) "
        "VALUES (?, ?, ?)",
        (ver["id"], target["id"], iso(now)),
    )
    conn.commit()
    ver = conn.execute("SELECT * FROM verification WHERE id = ?", (ver["id"],)).fetchone()
    _send_ask_email(ver, target, token)
    return {
        "status": "asked",
        "verification_id": ver["id"],
        "asked_member_id": target["id"],
    }


# 🥚 One does not simply send money to a stranger. (The Lord of the Rings)
# ---------------------------------------------------------------- inbound

def handle_inbound(conn, from_email: str, text: str, subject: str = "") -> dict:
    now = utcnow()
    sender = find_sender(conn, from_email)
    if sender is None:
        # Unknown / unverified sender: no processing, no reply (no address probing).
        return {"status": "ignored_unknown_sender"}

    text = (text or "").strip()
    if not text:
        return {"status": "ignored_empty"}

    hour_ago = iso(now - timedelta(hours=1))
    recent = conn.execute(
        "SELECT COUNT(*) FROM verification WHERE sender_member_id = ? AND created_at >= ?",
        (sender["id"], hour_ago),
    ).fetchone()[0]
    if recent >= settings.rate_limit_per_hour:
        mail.send_email(sender["email"], "Previše poruka", RATE_LIMIT_TEXT)
        return {"status": "rate_limited"}

    members = family_members(conn, sender["family_id"])
    others = [m for m in members if m["id"] != sender["id"]]
    amount = extract.extract_amount(text)
    account = extract.extract_account(text)
    phone = extract.extract_phone(text)
    money_request = extract.is_money_request(text)

    # Late reply to "Who do you think it looks like?"
    clar = conn.execute(
        "SELECT * FROM verification WHERE family_id = ? AND sender_member_id = ? "
        "AND status = 'clarify' AND created_at >= ? ORDER BY id DESC LIMIT 1",
        (sender["family_id"], sender["id"], iso(now - timedelta(hours=24))),
    ).fetchone()
    if clar is not None and not money_request:
        target = extract.find_claimed_member(text, others)
        if target is None:
            mail.send_email(sender["email"], "Na koga misliš da liči?", CLARIFY_TEXT)
            return {"status": "clarify_pending"}
        conn.execute(
            "UPDATE verification SET claimed_person_id = ? WHERE id = ?",
            (target["id"], clar["id"]),
        )
        conn.commit()
        return _start_ask(conn, clar, target, now)
    if clar is not None and money_request:
        conn.execute("UPDATE verification SET status = 'ignored' WHERE id = ?", (clar["id"],))
        conn.commit()

    if not money_request:
        mail.send_email(sender["email"], "Proveri poruku", IGNORED_TEXT)
        return {"status": "not_money_request"}

    target = extract.find_claimed_member(text, others)
    hmac_account = hmac_identifier(account) if account else None
    hmac_phone = hmac_identifier(phone) if phone else None
    hmac_message = hmac_identifier(extract.norm(text)) if text else None

    if vaccine_match(conn, sender["family_id"], hmac_account, hmac_phone):
        # Do not reveal anything about the other family.
        mail.send_email(sender["email"], "Upozorenje", VACCINE_WARNING_TEXT)

    cur = conn.execute(
        "INSERT INTO verification (family_id, sender_member_id, claimed_person_id, message_text, "
        "amount, account, hmac_account, hmac_phone, hmac_message, status, created_at, delete_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            sender["family_id"],
            sender["id"],
            target["id"] if target else None,
            text,
            amount,
            account,
            hmac_account,
            hmac_phone,
            hmac_message,
            "pending" if target else "clarify",
            iso(now),
            iso(now + timedelta(days=settings.retention_days)),
        ),
    )
    ver_id = cur.lastrowid
    conn.commit()
    ver = conn.execute("SELECT * FROM verification WHERE id = ?", (ver_id,)).fetchone()

    if target is None:
        mail.send_email(sender["email"], "Na koga misliš da liči?", CLARIFY_TEXT)
        return {"status": "clarify_pending", "verification_id": ver_id}

    return _start_ask(conn, ver, target, now)


# ---------------------------------------------------------------- signed webhook

def handle_agentboxd_event(conn, event: dict) -> dict:
    """Process one signed Agentboxd event at most once per message id.

    New mail can arrive as message.received, message.enriched and
    message.released with the same message id. The id is stored only after
    handling succeeds, so a withheld event (ignored, not stored) is still
    handled when its content arrives later.
    """
    parsed = agentboxd.parse_inbound_event(event)
    if parsed is None:
        return {"status": "ignored"}
    message_id = parsed["message_id"]
    seen = conn.execute(
        "SELECT 1 FROM processed_message WHERE message_id = ?", (message_id,)
    ).fetchone()
    if seen:
        return {"status": "duplicate"}
    result = handle_inbound(
        conn, parsed["from_email"], parsed["text"], parsed["subject"]
    )
    conn.execute(
        "INSERT OR IGNORE INTO processed_message (message_id, processed_at) VALUES (?, ?)",
        (message_id, iso(utcnow())),
    )
    conn.commit()
    return result


# ---------------------------------------------------------------- confirmation

def find_by_token(conn, token: str):
    return conn.execute(
        "SELECT * FROM verification WHERE token_hash = ?", (hash_token(token),)
    ).fetchone()


def get_confirm_info(conn, token: str) -> dict:
    """Read-only state for GET /confirm/:token. Never changes the database."""
    now = utcnow()
    ver = find_by_token(conn, token)
    if ver is None or ver["status"] in ("clarify", "ignored"):
        return {"state": "invalid", "status_code": 410,
                "message": "This link is not valid or has already expired."}
    if ver["status"] in ("yes", "no") or ver["used_at"]:
        return {"state": "answered", "status_code": 409,
                "message": "This link has already been used."}
    if ver["status"] != "pending":
        return {"state": "invalid", "status_code": 410,
                "message": "This link is no longer valid."}
    if not ver["token_expires_at"] or parse_iso(ver["token_expires_at"]) <= now:
        return {"state": "expired", "status_code": 410,
                "message": "This link has expired. Call the family member on the old number."}
    member = get_member(conn, ver["asked_member_id"])
    return {"state": "pending", "verification": ver, "member": member}


def confirm(conn, token: str, action: str, amount: str | None = None,
            account: str | None = None, confirmed: bool = False) -> dict:
    now = utcnow()
    ver = find_by_token(conn, token)
    if ver is None or ver["status"] in ("clarify", "ignored"):
        return {"ok": False, "error": "invalid_link", "status_code": 410}
    if ver["status"] in ("yes", "no") or ver["used_at"]:
        return {"ok": False, "error": "already_answered", "status_code": 409}
    if ver["status"] != "pending":
        return {"ok": False, "error": "invalid_link", "status_code": 410}
    if not ver["token_expires_at"] or parse_iso(ver["token_expires_at"]) <= now:
        return {"ok": False, "error": "expired", "status_code": 410}

    action = (action or "").strip().lower()
    if action not in ("yes", "no"):
        return {"ok": False, "error": "bad_action", "status_code": 400}

    member = get_member(conn, ver["asked_member_id"])
    sender = get_member(conn, ver["sender_member_id"])
    if member is None or sender is None:
        return {"ok": False, "error": "invalid_link", "status_code": 410}

    if action == "no":
        conn.execute(
            "UPDATE verification SET status = 'no', used_at = ?, answer_amount = NULL, "
            "answer_account = NULL WHERE id = ?",
            (iso(now), ver["id"]),
        )
        ver = conn.execute("SELECT * FROM verification WHERE id = ?", (ver["id"],)).fetchone()
        add_to_vaccine(conn, ver, now)
        conn.commit()
        pronoun = "ona" if (member["gender"] or "m") == "f" else "on"
        mail.send_email(
            sender["email"], "Ne šalji novac",
            f"Ne šalji novac. {member['name']} kaže da to nije {pronoun}.",
        )
        return {"ok": True, "status": "no"}

    # action == "yes"
    amount = (amount or "").strip()
    account = (account or "").strip()
    if not amount or not account:
        return {"ok": False, "error": "missing_amount_account", "status_code": 400}
    if not confirmed:
        return {"ok": False, "error": "not_confirmed", "status_code": 400}

    conn.execute(
        "UPDATE verification SET status = 'yes', used_at = ?, answer_amount = ?, "
        "answer_account = ? WHERE id = ?",
        (iso(now), amount, account, ver["id"]),
    )
    conn.commit()
    verb = "potvrdila" if (member["gender"] or "m") == "f" else "potvrdio"
    mail.send_email(
        sender["email"], "Zahtev je potvrđen",
        f"{member['name']} je {verb} ovaj zahtev: {amount} na račun {account}.",
    )
    return {"ok": True, "status": "yes"}


# ---------------------------------------------------------------- background jobs

def process_timeouts(conn, now: datetime | None = None) -> list[dict]:
    now = now or utcnow()
    rows = conn.execute(
        "SELECT * FROM verification WHERE status = 'pending' AND ask_expires_at IS NOT NULL "
        "AND ask_expires_at <= ?",
        (iso(now),),
    ).fetchall()
    results = []
    for ver in rows:
        members = family_members(conn, ver["family_id"])
        asked = {
            r["member_id"]
            for r in conn.execute(
                "SELECT member_id FROM verification_ask WHERE verification_id = ?",
                (ver["id"],),
            ).fetchall()
        }
        candidates = [
            m for m in members
            if m["id"] != ver["sender_member_id"] and m["id"] not in asked
        ]
        if candidates:
            nxt = candidates[0]  # already ordered by ask_order, id
            res = _start_ask(conn, ver, nxt, now)
            results.append({"verification_id": ver["id"], "action": "asked_next",
                            "member_id": res["asked_member_id"]})
            continue

        conn.execute(
            "UPDATE verification SET status = 'timeout', token_hash = NULL, "
            "ask_expires_at = NULL WHERE id = ?",
            (ver["id"],),
        )
        conn.commit()
        target = get_member(conn, ver["claimed_person_id"])
        sender = get_member(conn, ver["sender_member_id"])
        if target is not None:
            phone_txt = f" na stari broj {target['phone']}" if target["phone"] else " na stari broj"
            name_acc = _accusative(target["name"], target["gender"])
            msg = f"Još nije potvrđeno. Pozovi {name_acc}{phone_txt}."
        else:
            msg = "Još nije potvrđeno. Pozovi osobu na stari broj."
        if sender is not None:
            mail.send_email(sender["email"], "Još nije potvrđeno", msg)
        results.append({"verification_id": ver["id"], "action": "fallback"})
    return results


def cleanup(conn, now: datetime | None = None) -> int:
    now = now or utcnow()
    cur = conn.execute(
        "DELETE FROM verification WHERE delete_at IS NOT NULL AND delete_at <= ?",
        (iso(now),),
    )
    conn.execute(
        "DELETE FROM processed_message WHERE processed_at <= ?",
        (iso(now - timedelta(days=settings.retention_days)),),
    )
    conn.commit()
    return cur.rowcount


def run_jobs() -> None:
    with db.connect() as conn:
        process_timeouts(conn)
        cleanup(conn)
