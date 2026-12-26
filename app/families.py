"""Family sign-up: one small form, then every member confirms their address by email.

Nobody is asked a question before their address is confirmed, so an attacker
cannot type a stranger's address into the form and make us mail them a link.
"""
from __future__ import annotations

import re
import time
from datetime import timedelta

from . import mail
from .config import settings
from .security import hash_token, new_token
from .service import iso, utcnow

MAX_MEMBERS = 5
VERIFY_TTL_HOURS = 48
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")

# Small in-memory guard: this form sends mail to addresses we do not control yet.
_ATTEMPTS: dict[str, list[float]] = {}
_RATE_LIMIT = 3
_RATE_WINDOW = 3600.0


class FormError(Exception):
    """A problem with what the family typed."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def rate_ok(ip: str, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    recent = [t for t in _ATTEMPTS.get(ip, []) if now - t < _RATE_WINDOW]
    _ATTEMPTS[ip] = recent
    return len(recent) < _RATE_LIMIT


def note_attempt(ip: str, now: float | None = None) -> None:
    now = time.time() if now is None else now
    _ATTEMPTS.setdefault(ip, []).append(now)


def _clean(value: str | None) -> str:
    return (value or "").strip()


def _check_email(value: str, label: str) -> str:
    email = value.lower()
    if not EMAIL_RE.match(email):
        raise FormError(f"{label}: that email address does not look right.")
    return email


def parse_form(form: dict) -> dict:
    """Turn raw form fields into a validated registration, or raise FormError."""
    family_name = _clean(form.get("family_name"))
    grandma_name = _clean(form.get("grandma_name"))
    grandma_email = _clean(form.get("grandma_email"))
    consent = _clean(form.get("consent")).lower() in ("1", "on", "true", "yes")

    if not family_name:
        raise FormError("Give the family a name.")
    if not grandma_name:
        raise FormError("Grandma needs a name.")
    if not consent:
        raise FormError("The family has to agree before we store anything.")

    grandma_email = _check_email(grandma_email, "Grandma")

    members = []
    for index in range(MAX_MEMBERS):
        name = _clean(form.get(f"member_name_{index}"))
        email = _clean(form.get(f"member_email_{index}"))
        if not name and not email:
            continue
        if not name or not email:
            raise FormError(f"Member {index + 1} needs both a name and an email.")
        gender = "f" if _clean(form.get(f"member_gender_{index}")) == "f" else "m"
        members.append({"name": name, "email": _check_email(email, name), "gender": gender})

    if not members:
        raise FormError("Add at least one family member who can be asked.")

    emails = [grandma_email] + [m["email"] for m in members]
    if len(set(emails)) != len(emails):
        raise FormError("Every email address can appear only once.")

    return {
        "family_name": family_name,
        "grandma": {"name": grandma_name, "email": grandma_email, "gender": "f"},
        "members": members,
    }


def _send_verify_email(family_name: str, member, token: str) -> None:
    link = f"{settings.base_url}/verify-member/{token}"
    lines = [
        f"Zdravo {member['name']},",
        "",
        f"Porodica {family_name} te je dodala u Ask the Grandkid.",
        "Provera radi ovako: baka prosledi sumnjivu poruku, a agent pita pravog člana porodice.",
        "",
        "Potvrdi svoju adresu ovde:",
        link,
        "",
        f"Link važi {VERIFY_TTL_HOURS} sata. Ako te niko nije dodao, ignoriši ovaj mejl.",
        "Bez potvrde te niko neće pitati.",
    ]
    mail.send_email(member["email"], "Potvrdi svoju adresu — Ask the Grandkid", "\n".join(lines))


def create_family(conn, data: dict) -> dict:
    """Insert the family and every member, then mail each one a verify link."""
    now = utcnow()
    cur = conn.execute(
        "INSERT INTO family (name, language, consent_at, created_at) VALUES (?, 'sr', ?, ?)",
        (data["family_name"], iso(now), iso(now)),
    )
    family_id = cur.lastrowid

    people = [data["grandma"]] + data["members"]
    roles = ["baka"] + ["član"] * len(data["members"])
    expires = iso(now + timedelta(hours=VERIFY_TTL_HOURS))
    created = []
    for order, (person, role) in enumerate(zip(people, roles)):
        token = new_token()
        member = conn.execute(
            "INSERT INTO member (family_id, name, role, gender, email, ask_order, "
            "verified_at, verify_token_hash, verify_expires_at, active) "
            "VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, 1)",
            (
                family_id,
                person["name"],
                role,
                person.get("gender", "m"),
                person["email"],
                0 if role == "baka" else order,
                hash_token(token),
                expires,
            ),
        )
        created.append({"id": member.lastrowid, **person, "token": token})
    conn.commit()

    for person in created:
        _send_verify_email(data["family_name"], person, person["token"])
    return {"family_id": family_id, "members": created}


def find_verify_token(conn, token: str):
    if not token:
        return None
    return conn.execute(
        "SELECT * FROM member WHERE verify_token_hash = ? LIMIT 1", (hash_token(token),)
    ).fetchone()


def preview_member(conn, token: str) -> dict:
    """Look at a verify link without confirming it (safe for email scanners)."""
    member = find_verify_token(conn, token)
    if member is None:
        return {"ok": False, "state": "unknown", "status_code": 410,
                "message": "This confirmation link is not valid or was already used."}
    if member["verified_at"]:
        return {"ok": False, "state": "already", "status_code": 410,
                "message": "This address is already confirmed.", "member": member}
    expires = member["verify_expires_at"] or ""
    if expires and expires < iso(utcnow()):
        return {"ok": False, "state": "expired", "status_code": 410,
                "message": "This confirmation link has expired.", "member": member}
    family = conn.execute("SELECT * FROM family WHERE id = ?", (member["family_id"],)).fetchone()
    return {"ok": True, "state": "pending", "status_code": 200,
            "message": "", "member": member, "family": family}


def verify_member(conn, token: str) -> dict:
    """Confirm one address. Returns {ok, state, member, message}."""
    member = find_verify_token(conn, token)
    if member is None:
        return {"ok": False, "state": "unknown", "status_code": 410,
                "message": "This confirmation link is not valid or was already used."}
    if member["verified_at"]:
        return {"ok": False, "state": "already", "status_code": 410,
                "message": "This address is already confirmed.", "member": member}
    expires = member["verify_expires_at"] or ""
    if expires and expires < iso(utcnow()):
        return {"ok": False, "state": "expired", "status_code": 410,
                "message": "This confirmation link has expired.", "member": member}

    now = iso(utcnow())
    conn.execute(
        "UPDATE member SET verified_at = ?, verify_token_hash = NULL, "
        "verify_expires_at = NULL WHERE id = ?",
        (now, member["id"]),
    )
    conn.commit()
    family = conn.execute("SELECT * FROM family WHERE id = ?", (member["family_id"],)).fetchone()
    return {"ok": True, "state": "verified", "status_code": 200,
            "message": "Your address is confirmed.", "member": member, "family": family}
