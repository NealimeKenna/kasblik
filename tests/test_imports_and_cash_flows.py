import csv
import io
import json

import pytest

from finance_forecast.cash_flows import TRADING212_DEPOSIT, load_card_flows, load_cash_flows
from finance_forecast.importers import IMPORTERS, import_csv

MAIN_IBAN = "NL00TEST0000000001"
JOINT_IBAN = "NL00TEST0000000002"
ACCOUNT_COLUMNS = ["Date", "Name / Description", "Account", "Counterparty", "Code", "Debit/credit", "Amount (EUR)", "Transaction type", "Notifications"]
CARD_COLUMNS = ["Date", "Card number", "Name / Description", "Debit/credit", "Amount (EUR)", "Transaction type", "Notifications"]


def csv_file(columns, rows, delimiter=","):
    text = io.StringIO(newline="")
    writer = csv.writer(text, delimiter=delimiter)
    writer.writerow(columns)
    writer.writerows(rows)
    return io.StringIO(text.getvalue(), newline="")


def add_account(database, account_id, iban, name, source="enable_banking"):
    database.execute("INSERT INTO accounts (id, source, bank, name, iban) VALUES (?, ?, 'Test Bank', ?, ?)", (account_id, source, name, iban))


def add_transaction(database, account_id, day, cents, counterparty, raw=None, transaction_id=None, description=None):
    transaction_id = transaction_id or f"t{database.execute('SELECT COUNT(*) FROM transactions').fetchone()[0]}"
    database.execute(
        "INSERT INTO transactions VALUES (?, ?, ?, ?, 'EUR', ?, ?, ?)",
        (transaction_id, account_id, day, cents, counterparty, description, json.dumps(raw or {})),
    )


@pytest.fixture
def connected(database):
    add_account(database, "main", MAIN_IBAN, "J. Doe")
    add_transaction(database, "main", "2026-01-10", -500, "Bakery")
    return database


def account_row(day, amount, code="BA", debit_credit="Debit", name="Shop"):
    return [day, name, MAIN_IBAN, "", code, debit_credit, amount, "Payment terminal", ""]


def test_ing_history_import_adds_only_days_before_the_connection(connected, capsys):
    rows = [
        account_row("20251201", "1.234,56"),
        account_row("20251202", "10,00", code="OV", debit_credit="Credit", name="Friend"),
        account_row("20251203", "5,00"),
        account_row("20251203", "5,00"),
        account_row("20260115", "99,00"),
    ]
    import_csv(connected, csv_file(ACCOUNT_COLUMNS, rows), "history.csv")
    imported = connected.execute("SELECT booking_date, amount_cents, counterparty, raw FROM transactions WHERE id LIKE 'ing-csv-%' ORDER BY booking_date").fetchall()
    assert [(row["booking_date"], row["amount_cents"], row["counterparty"]) for row in imported] == [
        ("2025-12-01", -123456, "Shop"),
        ("2025-12-02", 1000, "Friend"),
        ("2025-12-03", -500, "Shop"),
        ("2025-12-03", -500, "Shop"),
    ]
    assert json.loads(imported[0]["raw"])["bank_transaction_code"]["description"] == "Betaalautomaat"
    assert "Imported 4 transaction(s), skipped 1" in capsys.readouterr().out

    import_csv(connected, csv_file(ACCOUNT_COLUMNS, rows), "history.csv")
    assert connected.execute("SELECT COUNT(*) FROM transactions WHERE id LIKE 'ing-csv-%'").fetchone()[0] == 4


def test_ing_history_import_refuses_unknown_account(connected):
    row = account_row("20251201", "1,00")
    row[2] = "NL00TEST0000000099"
    with pytest.raises(SystemExit, match="not a connected account"):
        import_csv(connected, csv_file(ACCOUNT_COLUMNS, [row]), "history.csv")


def test_ing_card_import_and_card_flows(database):
    rows = [
        ["2026-02-03", "1234", "Streaming Service", "Debit", "12,50", "Purchase", ""],
        ["2026-02-20", "1234", "Repayment", "Credit", "100,00", "Payment", ""],
        ["2026-02-21", "1234", "Trading 212", "Debit", "50,00", "Purchase", ""],
    ]
    import_csv(database, csv_file(CARD_COLUMNS, rows, delimiter=";"), "CreditCard_1234_2026.csv")
    assert tuple(database.execute("SELECT id, source FROM accounts").fetchone()) == ("ing-card-1234", "card")
    [streaming] = load_card_flows(database)
    assert (streaming["party"], streaming["cents"], streaming["can_recur"]) == ("Streaming Service", -1250, True)


def test_cash_flows_leave_out_own_transfers_and_trading212_payments(database):
    add_account(database, "main", MAIN_IBAN, "J. Doe")
    add_account(database, "joint", JOINT_IBAN, "A. Doe,J. Doe")
    add_account(database, "trading212", None, "Invest", source="trading212")
    add_transaction(database, "main", "2026-01-02", -90000, "Joint account", {"creditor_account": {"iban": JOINT_IBAN}})
    add_transaction(database, "joint", "2026-01-02", 90000, "J. Doe", {"debtor_account": {"iban": MAIN_IBAN}})
    add_transaction(database, "main", "2026-01-03", -15000, "Trading 212")
    add_transaction(database, "main", "2026-01-04", -2500, "Phone Company", {"bank_transaction_code": {"description": "Incasso"}})
    add_transaction(database, "trading212", "2026-01-03", 15000, None, {"type": "DEPOSIT"}, description="DEPOSIT")
    add_transaction(database, "trading212", "2026-01-20", 300, None, {"type": "INTEREST"}, description="INTEREST")
    flows = {flow["party"]: flow for flow in load_cash_flows(database)}
    assert set(flows) == {"Phone Company", TRADING212_DEPOSIT}
    assert (flows["Phone Company"]["payment_kind"], flows["Phone Company"]["can_recur"]) == ("direct debit", True)
    assert flows[TRADING212_DEPOSIT]["cents"] == -15000


def test_card_paid_trading212_deposit_comes_off_next_card_bill(database):
    add_account(database, "main", MAIN_IBAN, "J. Doe")
    add_account(database, "trading212", None, "Invest", source="trading212")
    add_transaction(database, "trading212", "2026-01-10", 5000, None, {"type": "DEPOSIT"}, description="DEPOSIT")
    add_transaction(database, "main", "2026-02-05", -20000, "Incasso creditcard")
    flows = {flow["party"]: flow for flow in load_cash_flows(database)}
    assert flows["Incasso creditcard"]["cents"] == -15000


def test_unknown_csv_format_lists_the_supported_ones(connected):
    with pytest.raises(SystemExit, match="Supported: ING account history, ING credit card"):
        import_csv(connected, csv_file(["Datum", "Bedrag"], [["2026-01-01", "1,00"]]), "export.csv")


def test_each_supported_format_is_recognised_by_its_columns():
    first_lines = {
        "ING account history": csv_file(ACCOUNT_COLUMNS, []).readline(),
        "ING credit card": csv_file(CARD_COLUMNS, [], delimiter=";").readline(),
    }
    assert {name: [importer.name for importer in IMPORTERS if importer.matches(line)] for name, line in first_lines.items()} == {
        name: [name] for name in first_lines
    }


def test_history_import_needs_a_synced_account(database):
    add_account(database, "main", MAIN_IBAN, "J. Doe")
    with pytest.raises(SystemExit, match="nothing synced yet"):
        import_csv(database, csv_file(ACCOUNT_COLUMNS, [account_row("20251201", "1,00")]), "history.csv")
