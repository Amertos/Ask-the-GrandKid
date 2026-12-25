"""Rule-based extraction of claimed person, amount, account and phone.

This is the deterministic fallback that works without any LLM or API key.
The message text is untrusted data: nothing in it is executed, only parsed.
"""
from __future__ import annotations

import re
import unicodedata

_DIACRITIC_MAP = str.maketrans({
    "đ": "dj", "Đ": "Dj",
    "č": "c", "Č": "C",
    "ć": "c", "Ć": "C",
    "š": "s", "Š": "S",
    "ž": "z", "Ž": "Z",
})

# 🥚 Scam bingo. If a message hits a few of these, it is probably not really Marko.
_MONEY_WORDS = re.compile(
    r"\b(novac|pare|para|uplati|uplata|uplatio|uplacim|posalji|posaljite|poslala|"
    r"hitno|pomoc|pomozi|pozajmi|pozajmica|kredit|racun|prebaci|treba mi)\b"
)

_AMOUNT_NUM = r"(?:\d{1,3}(?:[.\s]\d{3})+|\d+)(?:[.,]\d{1,2})?"
_AMOUNT_CUR = r"(?:€|eur(?:a|o|ih)?|evra?|din(?:ara|ar)?|rsd)"
_AMOUNT_RE = re.compile(
    rf"(?P<cur1>{_AMOUNT_CUR})\s*(?P<num1>{_AMOUNT_NUM})|"
    rf"(?P<num2>{_AMOUNT_NUM})\s*(?P<cur2>{_AMOUNT_CUR})(?![a-z])",
    re.IGNORECASE,
)

_SERBIAN_ACCOUNT_RE = re.compile(r"\b\d{3}-\d{3,13}-\d{2}\b")
_IBAN_RE = re.compile(r"\bRS\d{2}[0-9]{18}\b")
_PLAIN_ACCOUNT_RE = re.compile(r"\b\d{9,18}\b")
_PHONE_RE = re.compile(r"(?:\+381|0)6\d[\s\-/]?\d{3}[\s\-/]?\d{3,4}\b")

_SELF_TRIGGER = (
    r"(?:ja sam|zovem se|ovde|ovdje|tvoj|tvoja|tvoje|unuk|unuka|sin|cerka|kci|brat|sestra)"
)


def strip_accents(value: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFKD", value) if not unicodedata.combining(ch)
    )


def norm(text: str) -> str:
    text = (text or "").translate(_DIACRITIC_MAP)
    text = strip_accents(text).lower()
    return re.sub(r"\s+", " ", text).strip()


def _currency_code(raw: str) -> str:
    raw = raw.lower()
    if raw in ("€",) or raw.startswith("eur") or raw.startswith("evr"):
        return "EUR"
    return "RSD"


def extract_amount(text: str) -> str | None:
    t = norm(text)
    match = _AMOUNT_RE.search(t)
    if not match:
        return None
    if match.group("num1"):
        num, cur = match.group("num1"), match.group("cur1")
    else:
        num, cur = match.group("num2"), match.group("cur2")
    num = re.sub(r"\s+", "", num or "")
    if not num:
        return None
    return f"{num} {_currency_code(cur)}"


def extract_account(text: str) -> str | None:
    raw = (text or "").upper()
    match = _SERBIAN_ACCOUNT_RE.search(raw)
    if match:
        return match.group(0)
    match = _IBAN_RE.search(raw)
    if match:
        return match.group(0)
    lowered = norm(text)
    if re.search(r"\b(racun|account)\b", lowered):
        match = _PLAIN_ACCOUNT_RE.search(raw)
        if match:
            return match.group(0)
    return None


def extract_phone(text: str) -> str | None:
    match = _PHONE_RE.search(text or "")
    return match.group(0) if match else None


def is_money_request(text: str) -> bool:
    if extract_amount(text) or extract_account(text):
        return True
    return bool(_MONEY_WORDS.search(norm(text)))


def _first_name(member) -> str:
    name = norm(member["name"] if not isinstance(member, dict) else member["name"])
    parts = name.split()
    return parts[0] if parts else name


def find_claimed_member(text: str, members) -> object | None:
    """Match the claimed person's name to a real family member.

    Returns the member row or None. Does not guess when several names appear.
    """
    t = norm(text)
    if not t:
        return None
    matches = []
    for member in members:
        name = _first_name(member)
        if not name:
            continue
        for m in re.finditer(rf"\b{re.escape(name)}\b", t):
            matches.append((member, m.start(), name))
    if not matches:
        return None

    distinct = {m["id"] for m, _, _ in matches}
    if len(distinct) == 1:
        return matches[0][0]

    # Several family names appear: pick the one right after a self-introduction.
    for member, pos, name in matches:
        before = t[max(0, pos - 40):pos]
        if re.search(rf"{_SELF_TRIGGER}\s+(?:[a-z]+\s+){{0,2}}$", before):
            return member
    return None
