import re

from app import db, mail
from app.families import parse_form, FormError
from tests.conftest import ingest


def _form(**over):
    data = {
        "family_name": "Porodica Petrović",
        "grandma_name": "Milica",
        "grandma_email": "baka@petrovic.rs",
        "member_name_0": "Marko",
        "member_email_0": "marko@petrovic.rs",
        "member_gender_0": "m",
        "member_name_1": "Ana",
        "member_email_1": "ana@petrovic.rs",
        "member_gender_1": "f",
        "consent": "1",
    }
    data.update(over)
    return data


def _links_from_mail():
    return re.findall(r"http://testserver/verify-member/([A-Za-z0-9_\-]+)", mail.OUTBOX[-1]["body"])


def _register(client, **over):
    return client.post("/families", data=_form(**over))


def test_register_creates_family_and_mails_every_member(client):
    resp = _register(client)
    assert resp.status_code == 200
    assert "Check your email" in resp.text
    assert len(mail.OUTBOX) == 3  # grandma + two members
    assert {m["to"] for m in mail.OUTBOX} == {
        "baka@petrovic.rs", "marko@petrovic.rs", "ana@petrovic.rs"
    }
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM member ORDER BY ask_order").fetchall()
    assert [r["name"] for r in rows] == ["Milica", "Marko", "Ana"]
    assert all(r["verified_at"] is None for r in rows)
    assert all(r["verify_token_hash"] for r in rows)


def test_form_needs_consent_and_a_member(client):
    resp = _register(client, consent="")
    assert resp.status_code == 400
    assert "agree" in resp.text
    assert mail.OUTBOX == []

    resp = _register(client, member_name_0="", member_email_0="",
                     member_name_1="", member_email_1="")
    assert resp.status_code == 400
    assert "at least one" in resp.text


def test_duplicate_email_is_rejected():
    with_form = _form(member_email_0="baka@petrovic.rs")
    try:
        parse_form(with_form)
    except FormError as exc:
        assert "only once" in exc.message
    else:
        raise AssertionError("duplicate email should fail")


def test_opening_the_link_does_not_confirm(client):
    _register(client)
    token = _links_from_mail()[0]
    with db.connect() as conn:
        before = conn.execute("SELECT COUNT(*) FROM member WHERE verified_at IS NOT NULL").fetchone()[0]

    resp = client.get(f"/verify-member/{token}")
    assert resp.status_code == 200
    assert "Check your email" not in resp.text

    with db.connect() as conn:
        after = conn.execute("SELECT COUNT(*) FROM member WHERE verified_at IS NOT NULL").fetchone()[0]
    assert before == after == 0


def test_confirm_once_then_link_is_dead(client):
    _register(client)
    token = _links_from_mail()[0]

    resp = client.post(f"/verify-member/{token}")
    assert resp.status_code == 200
    assert "Address confirmed" in resp.text

    again = client.post(f"/verify-member/{token}")
    assert again.status_code == 410


def _grandma_token():
    return _links_from_mail()[0]


def test_unverified_sender_is_ignored_then_asked_after_confirm(client):
    _register(client)
    grandma_token = _grandma_token()  # first mail is grandma, she is the sender

    not_yet = ingest(client, "baka@petrovic.rs", "Bako, ja sam Marko, treba mi 300 evra.")
    assert not_yet.status_code == 200
    assert not_yet.json()["status"] == "ignored_unknown_sender"

    client.post(f"/verify-member/{grandma_token}")

    with db.connect() as conn:
        conn.execute("UPDATE member SET verified_at = '2026-12-26T00:00:00+00:00' "
                     "WHERE verified_at IS NULL")
        conn.commit()

    now_ok = ingest(client, "baka@petrovic.rs", "Bako, ja sam Marko, treba mi 300 evra.")
    assert now_ok.status_code == 200
    assert now_ok.json()["status"] == "asked"


def test_families_page_renders(client):
    resp = client.get("/families")
    assert resp.status_code == 200
    assert "Add your family" in resp.text
