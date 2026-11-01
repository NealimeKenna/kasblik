import json

import pytest

from finance_forecast.banks import clean_description
from finance_forecast.cash_flows import load_cash_flows
from finance_forecast.payment_kinds import CARD, CASH, DIRECT_DEBIT, OTHER, TRANSFER, payment_kind


@pytest.mark.parametrize("code, kind", [
    ({"code": "PMNT-CCRD-POSD"}, CARD),
    ({"code": "PMNT-CCRD-CWDL"}, CASH),
    ({"code": "PMNT", "sub_code": "RDDT-ESDD"}, DIRECT_DEBIT),
    ({"code": "PMNT-ICDT-STDO"}, TRANSFER),
    ({"code": "CARD_PAYMENT"}, CARD),
    ({"code": "ATM"}, CASH),
    ({"code": "TOPUP"}, TRANSFER),
    ({"description": "Betaalautomaat"}, CARD),
    ({"description": "Geldautomaat"}, CASH),
    ({"description": "Incasso"}, DIRECT_DEBIT),
    ({"description": "iDEAL | Wero"}, TRANSFER),
    ({"description": "Diversen"}, OTHER),
    ({"description": "Kartenzahlung girocard"}, CARD),
    ({"description": "SEPA-Lastschrift"}, DIRECT_DEBIT),
    ({"description": "Überweisung"}, TRANSFER),
    ({"description": "Prélèvement SEPA"}, DIRECT_DEBIT),
    ({"description": "Retrait DAB"}, CASH),
    ({"description": "ATM card withdrawal"}, CASH),
    ({"description": "Deposit"}, None),
    ({"code": None, "description": None}, None),
    (None, None),
])
def test_payment_kind(code, kind):
    assert payment_kind(code) == kind


def add_payment(database, number, cents, party, code=None, other_iban=None):
    raw = {"bank_transaction_code": code, **({"creditor_account": {"iban": other_iban}} if other_iban else {})}
    database.execute(
        "INSERT INTO transactions VALUES (?, 'main', ?, ?, 'EUR', ?, NULL, ?)",
        (f"t{number}", f"2026-{number % 12 + 1:02d}-05", cents, party, json.dumps(raw)),
    )


def test_unknown_bank_shops_cannot_recur_but_fixed_card_subscriptions_can(database):
    database.execute("INSERT INTO accounts (id, source, bank, iban) VALUES ('main', 'enable_banking', 'Other Bank', 'DE00TEST1')")
    payments = [(-4210, "Supermarket"), (-1999, "Supermarket"), (-3375, "Supermarket"), (-1299, "Streaming"), (-1299, "Streaming"), (-1299, "Streaming")]
    payments += [(-2500, "Phone"), (-2600, "Phone"), (-2700, "Phone"), (-5000, "Card Shop"), (-5000, "Card Shop")]
    for number, (cents, party) in enumerate(payments):
        other_iban = "DE00PHONE" if party == "Phone" else None
        code = {"code": "PMNT-CCRD-POSD"} if party == "Card Shop" else None
        add_payment(database, number, cents, party, code, other_iban)
    can_recur = {flow["party"]: flow["can_recur"] for flow in load_cash_flows(database)}
    assert can_recur == {"Supermarket": False, "Streaming": True, "Phone": True, "Card Shop": False}


def test_description_noise_is_only_cut_for_its_own_bank():
    description = "Demo Energie Periode 01-10-2026 t/m 31-10-2026"
    assert clean_description("ING", description) == "Demo Energie"
    assert clean_description("Other Bank", description) == description
