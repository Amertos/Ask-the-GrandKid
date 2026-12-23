from app import extract


def test_extract_amount_variants():
    assert extract.extract_amount("Treba mi 300€ hitno") == "300 EUR"
    assert extract.extract_amount("Pošalji 25.000 dinara") == "25.000 RSD"
    assert extract.extract_amount("uplati EUR 450") == "450 EUR"
    assert extract.extract_amount("300 evra") == "300 EUR"
    assert extract.extract_amount("samo kako si") is None


def test_extract_account_variants():
    assert extract.extract_account("na račun 160-1234567890123-12") == "160-1234567890123-12"
    assert extract.extract_account("IBAN RS35260005601001611379") == "RS35260005601001611379"
    assert extract.extract_account("uplati na racun 1234567890123") == "1234567890123"
    assert extract.extract_account("nema računa") is None


def test_extract_phone():
    assert extract.extract_phone("pozovi 060 123 4567") == "060 123 4567"
    assert extract.extract_phone("nema telefona") is None


def test_find_claimed_member_does_not_guess():
    members = [
        {"id": 1, "name": "Milica"},
        {"id": 2, "name": "Marko"},
        {"id": 3, "name": "Ana"},
    ]
    assert extract.find_claimed_member("Bako, ja sam Marko, hitno mi treba novac", members)["id"] == 2
    assert extract.find_claimed_member("Bako, ja sam, hitno mi treba novac", members) is None
    assert extract.find_claimed_member("Marko i Ana treba da dođu", members) is None
    assert extract.find_claimed_member("Bako, ja sam Ana, hitno", members)["id"] == 3


def test_money_request_detection():
    assert extract.is_money_request("Bako, hitno mi treba pomoć")
    assert extract.is_money_request("Pošalji pare na račun")
    assert not extract.is_money_request("Kako si, čujemo se sutra")
