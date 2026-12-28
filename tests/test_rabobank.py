import csv
import io
import json
from datetime import date, timedelta

import pytest

from kasblik.cash_flows import load_card_flows, load_cash_flows
from kasblik.dates import add_months, month_start
from kasblik.importers import IMPORTERS, decode_csv, import_csv
from kasblik.model import build_model
from kasblik.queries import accounts_overview
from kasblik.timeline import build_timeline

MAIN_IBAN = "NL00RABO0000000001"
SAVINGS_IBAN = "NL00RABO0000000002"
SAVINGS_COLUMNS = [
    "IBAN/BBAN", "Munt", "BIC", "Volgnr", "Datum", "Rentedatum", "Bedrag", "Saldo na trn", "Tegenrekening IBAN/BBAN", "Naam tegenpartij",
    "Naam uiteindelijke partij", "Naam initiërende partij", "BIC tegenpartij", "Code", "Batch ID", "Transactiereferentie", "Machtigingskenmerk",
    "Incassant ID", "Betalingskenmerk", "Omschrijving-1", "Omschrijving-2", "Omschrijving-3", "Reden retour", "Oorspr bedrag", "Oorspr munt", "Koers",
]
CARD_COLUMNS = [
    "Tegenrekening IBAN", "Munt", "Creditcard Nummer", "Productnaam", "Creditcard Regel1", "Creditcard Regel2", "Transactiereferentie", "Datum",
    "Bedrag", "Omschrijving", "Oorspr bedrag", "Oorspr munt", "Koers",
]
BILL = {"code": "74", "sub_code": "cc", "description": "Debit entry Creditcard"}
TOP_UP = {"code": "75", "sub_code": "cc", "description": "Funding CreditCard"}


def csv_text(columns, rows):
    text = io.StringIO(newline="")
    writer = csv.DictWriter(text, columns, restval="", quoting=csv.QUOTE_ALL)
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue()


def import_rows(database, columns, rows):
    import_csv(database, io.StringIO(csv_text(columns, rows), newline=""), "export.csv")


def savings_row(number, day, amount, balance, other=MAIN_IBAN, name="J. Doe", description="Sparen"):
    return {
        "IBAN/BBAN": SAVINGS_IBAN, "Munt": "EUR", "Volgnr": f"{number:018}", "Datum": str(day), "Bedrag": amount, "Saldo na trn": balance,
        "Tegenrekening IBAN/BBAN": other, "Naam tegenpartij": name, "Code": "db", "Omschrijving-1": description,
    }


def card_row(number, day, amount, description):
    return {
        "Tegenrekening IBAN": MAIN_IBAN, "Munt": "EUR", "Creditcard Nummer": "1234", "Transactiereferentie": f"C{number:012}", "Datum": str(day),
        "Bedrag": amount, "Omschrijving": description,
    }


def bank_transaction(database, day, cents, party="Shop", code=None, other_iban=None, description=None):
    raw = {"bank_transaction_code": code, "creditor_account" if cents < 0 else "debtor_account": {"iban": other_iban} if other_iban else None}
    number = database.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    database.execute("INSERT INTO transactions VALUES (?, 'main', ?, ?, 'EUR', ?, ?, ?)", (f"t{number}", str(day), cents, party, description, json.dumps(raw)))


@pytest.fixture
def connected(database):
    database.execute("INSERT INTO accounts (id, source, bank, name, iban) VALUES ('main', 'enable_banking', 'Rabobank', 'J. Doe', ?)", (MAIN_IBAN,))
    bank_transaction(database, "2026-01-02", -100)
    return database


def spending(database):
    return sorted((str(flow["date"]), flow["party"], flow["cents"]) for flow in load_cash_flows(database) if flow["party"] != "Shop")


def savings_balance(database):
    return next(account["balance"] for account in accounts_overview(database) if account["source"] == "savings")


def test_savings_import_creates_the_account_with_its_balance(connected):
    rows = [savings_row(1, "2026-01-05", "+1.000,00", "+11.000,50"), savings_row(2, "2026-02-05", "-200,50", "+10.800,00")]
    import_rows(connected, SAVINGS_COLUMNS, rows)
    [account] = [account for account in accounts_overview(connected) if account["source"] == "savings"]
    assert (account["bank"], account["iban"], account["balance"]) == ("Rabobank", SAVINGS_IBAN, 1080000)
    stored = connected.execute("SELECT booking_date, amount_cents FROM transactions WHERE account_id != 'main' ORDER BY booking_date").fetchall()
    assert [tuple(row) for row in stored] == [("2026-01-05", 100000), ("2026-02-05", -20050)]


def test_overlapping_savings_exports_add_only_new_rows_and_keep_the_newest_balance(connected):
    first = [savings_row(1, "2026-01-05", "+10,00", "+10,00"), savings_row(2, "2026-01-05", "+10,00", "+20,00")]
    newer = [{**first[1], "Omschrijving-1": "Sparen, reworded"}, savings_row(3, "2026-03-05", "+5,00", "+25,00")]
    import_rows(connected, SAVINGS_COLUMNS, first)
    import_rows(connected, SAVINGS_COLUMNS, newer)
    import_rows(connected, SAVINGS_COLUMNS, first)
    assert connected.execute("SELECT COUNT(*) FROM transactions WHERE account_id != 'main'").fetchone()[0] == 3
    assert savings_balance(connected) == 2500


def test_newest_first_savings_export_uses_the_last_balance_of_the_day(connected):
    rows = [savings_row(1, "2026-01-05", "+10,00", "+10,00"), savings_row(2, "2026-01-05", "+10,00", "+20,00")]
    import_rows(connected, SAVINGS_COLUMNS, rows[::-1])
    assert savings_balance(connected) == 2000


def test_savings_import_refuses_an_account_the_bank_connection_already_has(connected):
    with pytest.raises(SystemExit, match="already connected"):
        import_rows(connected, SAVINGS_COLUMNS, [{**savings_row(1, "2026-01-05", "+1,00", "+1,00"), "IBAN/BBAN": MAIN_IBAN}])
    assert connected.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 1


def test_savings_transfers_do_not_count_in_either_direction_but_interest_does(connected):
    bank_transaction(connected, "2026-01-05", -100000, "My savings", other_iban=SAVINGS_IBAN)
    bank_transaction(connected, "2026-02-05", 5000, "My savings", other_iban=SAVINGS_IBAN)
    assert len(spending(connected)) == 2
    rows = [
        savings_row(1, "2025-12-31", "+7,00", "+7,00", other="1000000000", name="", description="Rente 2025"),
        savings_row(2, "2026-01-05", "+1.000,00", "+1.007,00"),
        savings_row(3, "2026-02-06", "-50,00", "+957,00"),
        savings_row(4, "2026-03-31", "+3,00", "+960,00", other="1000000000", name="", description="Rente   "),
    ]
    import_rows(connected, SAVINGS_COLUMNS, rows)
    assert spending(connected) == [("2026-03-31", "Rente", 300)]


def test_savings_balance_follows_later_transfers_in_the_connected_account(connected):
    import_rows(connected, SAVINGS_COLUMNS, [savings_row(1, "2026-03-02", "+100,00", "+100,00"), savings_row(2, "2026-03-03", "+20,00", "+120,00")])
    bank_transaction(connected, "2026-03-01", -10000, other_iban=SAVINGS_IBAN)
    bank_transaction(connected, "2026-03-03", -2000, other_iban=SAVINGS_IBAN)
    assert savings_balance(connected) == 12000
    bank_transaction(connected, "2026-03-03", -2000, other_iban=SAVINGS_IBAN)
    bank_transaction(connected, "2026-04-01", 500, other_iban=SAVINGS_IBAN)
    assert savings_balance(connected) == 13500


def test_savings_are_part_of_the_bank_balance_now_and_in_the_past(connected):
    today = date.today()
    connected.execute("INSERT INTO balances VALUES ('main', ?, 50000, 'EUR')", (today.isoformat(),))
    bank_transaction(connected, today - timedelta(days=100), -100)
    bank_transaction(connected, today - timedelta(days=10), -3000, other_iban=SAVINGS_IBAN)
    import_rows(connected, SAVINGS_COLUMNS, [savings_row(1, today - timedelta(days=50), "+100,00", "+100,00")])
    model = build_model(connected, today)
    assert model["balance_now"] == 63000
    [before_transfer] = build_timeline(connected, model, today - timedelta(days=11), today - timedelta(days=11), "day")
    [before_savings] = build_timeline(connected, model, today - timedelta(days=51), today - timedelta(days=51), "day")
    assert (before_transfer["balance"], before_savings["balance"]) == (63000, 53000)


CARD_ROWS = [
    card_row(1, "2026-01-05", "-12,50", "Streaming*Service   Amsterdam   NL"),
    card_row(2, "2026-01-06", "-100,00", "Hotel   Paris   FR"),
    card_row(3, "2026-01-06", "-2,00", "Koersopslag"),
    card_row(4, "2026-01-10", "+50,00", "J Doe OVERBOEKING VAN REKENING NAAR CREDITCARD"),
    card_row(5, "2026-01-20", "+30,00", "Hotel   Paris   FR"),
    card_row(6, "2026-01-28", "+34,50", "Verrekening vorig overzicht"),
    card_row(7, "2026-02-03", "-40,00", "Bookshop   Utrecht   NL"),
]
PURCHASES = [
    ("2026-01-05", "Streaming*Service", -1250),
    ("2026-01-06", "Hotel", -10000),
    ("2026-01-06", "Koersopslag", -200),
    ("2026-01-20", "Hotel", 3000),
    ("2026-02-03", "Bookshop", -4000),
]


def test_card_purchases_replace_the_bill_and_top_ups(connected):
    bank_transaction(connected, "2026-01-10", -5000, "Card top-up", TOP_UP, description="naar creditcard")
    bank_transaction(connected, "2026-01-27", -3450, "Rabobank", BILL)
    assert len(spending(connected)) == 2
    import_rows(connected, CARD_COLUMNS, CARD_ROWS)
    import_rows(connected, CARD_COLUMNS, CARD_ROWS)
    assert spending(connected) == PURCHASES
    assert load_card_flows(connected) == []


def test_card_payments_the_file_does_not_know_still_count(connected):
    bank_transaction(connected, "2026-01-03", -7700, "Rabobank", BILL)
    bank_transaction(connected, "2026-01-27", -3450, "Rabobank", BILL)
    bank_transaction(connected, "2026-01-27", -9900, "Other card", BILL)
    import_rows(connected, CARD_COLUMNS, CARD_ROWS)
    assert set(spending(connected)) - set(PURCHASES) == {("2026-01-03", "Rabobank", -7700), ("2026-01-27", "Other card", -9900)}


def test_bill_after_the_card_file_counts_only_what_the_file_does_not_explain(connected):
    import_rows(connected, CARD_COLUMNS, CARD_ROWS)
    bank_transaction(connected, "2026-02-27", -4600, "Rabobank", BILL)
    assert set(spending(connected)) - set(PURCHASES) == {("2026-02-27", "Rabobank", -600)}
    bank_transaction(connected, "2026-03-27", -1000, "Rabobank", BILL)
    assert set(spending(connected)) - set(PURCHASES) == {("2026-02-27", "Rabobank", -600), ("2026-03-27", "Rabobank", -1000)}


def test_card_file_starting_mid_statement_knows_what_is_unpaid(connected):
    rows = [card_row(1, "2026-01-20", "-10,00", "Shop A"), card_row(2, "2026-01-28", "+90,00", "Verrekening vorig overzicht"), card_row(3, "2026-02-03", "-40,00", "Shop B")]
    import_rows(connected, CARD_COLUMNS, rows)
    bank_transaction(connected, "2026-02-27", -4000, "Rabobank", BILL)
    assert spending(connected) == [("2026-01-20", "Shop A", -1000), ("2026-02-03", "Shop B", -4000)]


def test_unpaid_card_purchases_leave_the_forecast_balance_at_the_next_bill(connected):
    today = date.today()
    connected.execute("INSERT INTO balances VALUES ('main', ?, 50000, 'EUR')", (today.isoformat(),))
    last_bill = today - timedelta(days=20)
    bank_transaction(connected, last_bill, -1000, "Rabobank", BILL)
    rows = [
        card_row(1, last_bill - timedelta(days=5), "-10,00", "Shop A"),
        card_row(2, last_bill, "+10,00", "Verrekening vorig overzicht"),
        card_row(3, today - timedelta(days=1), "-40,00", "Shop B"),
    ]
    import_rows(connected, CARD_COLUMNS, rows)
    model = build_model(connected, today)
    due = add_months(last_bill, 1)
    before, after = (build_timeline(connected, model, day, day, "day")[0] for day in (due - timedelta(days=1), due))
    assert after["balance"] - before["balance"] - after["net"] == -4000


def test_card_subscription_recurs_under_its_own_name(connected):
    today = date.today()
    connected.execute("INSERT INTO balances VALUES ('main', ?, 50000, 'EUR')", (today.isoformat(),))
    first = month_start(today, -3)
    bank_transaction(connected, first, -100)
    rows = [card_row(offset, add_months(first, offset), "-9,99", "Music   Stockholm   SE") for offset in range(1, 4)]
    import_rows(connected, CARD_COLUMNS, rows)
    assert ("Music", "monthly", -999) in {(payment["party"], payment["period"], payment["cents"]) for payment in build_model(connected, today)["active"]}


def test_windows_encoded_exports_are_read():
    text = csv_text(SAVINGS_COLUMNS, [savings_row(1, "2026-01-05", "+1,00", "+1,00", name="Zoë")])
    assert decode_csv(text.encode("cp1252")) == text
    assert decode_csv(text.encode("utf-8-sig")) == text


def test_rabobank_formats_are_recognised_by_their_columns():
    for name, columns in {"Rabobank savings account": SAVINGS_COLUMNS, "Rabobank credit card": CARD_COLUMNS}.items():
        first_line = csv_text(columns, []).splitlines()[0]
        assert [importer.name for importer in IMPORTERS if importer.matches(first_line)] == [name]
