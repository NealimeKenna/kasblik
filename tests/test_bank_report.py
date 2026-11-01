import json

from kasblik.bank_report import bank_codes_report


def test_report_shows_payment_types_but_no_personal_details(database):
    database.execute("INSERT INTO accounts (id, source, bank, name, iban) VALUES ('main', 'enable_banking', 'Other Bank', 'J. Doe', 'DE00SECRET1234')")
    payments = [("PMNT-CCRD-POSD", "Supermarket Secretstraat", -4210)] * 3 + [("XYZ-UNKNOWN", "Gym", -2500)] * 3 + [("RARE", "Rare Shop", -100)]
    for number, (code, party, cents) in enumerate(payments):
        raw = {"bank_transaction_code": {"code": code}, "creditor": {"name": party}, "creditor_account": {"iban": "DE00OTHER5678"}}
        database.execute("INSERT INTO transactions VALUES (?, 'main', '2026-01-05', ?, 'EUR', ?, 'note', ?)", (f"t{number}", cents, party, json.dumps(raw)))
    report = bank_codes_report(database)
    assert 'code "PMNT-CCRD-POSD" -> card' in report
    assert 'code "XYZ-UNKNOWN" -> not recognised' in report
    assert "1 payment type(s) seen fewer than 3 times left out" in report
    assert "Other Bank (DE), from the bank connection: 7 transactions" in report
    for secret in ("SECRET", "OTHER5678", "Secretstraat", "Gym", "J. Doe", "4210", "Rare"):
        assert secret not in report


def test_report_before_any_sync(database):
    assert "connect a bank and sync first" in bank_codes_report(database)
