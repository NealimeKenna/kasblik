import re

from finance_forecast.database import to_cents
from finance_forecast.importers.common import CARD, HISTORY, Importer, add_card_transactions, add_history

CARD_ACCOUNT_NUMBER = re.compile(r"CreditCard_(\d+)_")
ING_CSV_PAYMENT_TYPES = {
    "BA": "Betaalautomaat",
    "DV": "Diversen",
    "GM": "Geldautomaat",
    "GT": "Online bankieren",
    "IC": "Incasso",
    "ID": "iDEAL",
    "IW": "iDEAL | Wero",
    "OV": "Overschrijving",
    "ST": "Storting",
    "VZ": "Verzamelbetaling",
}


def import_history(database, rows, filename):
    transactions = []
    for row in rows:
        is_debit = row["Debit/credit"] == "Debit"
        amount_cents = to_cents(row["Amount (EUR)"].replace(".", "").replace(",", "."))
        transactions.append(
            {
                "iban": row["Account"],
                "booking_date": f"{row['Date'][:4]}-{row['Date'][4:6]}-{row['Date'][6:]}",
                "cents": -amount_cents if is_debit else amount_cents,
                "currency": "EUR",
                "counterparty": row["Name / Description"].strip(),
                "description": row["Notifications"],
                "raw": {
                    "source": "ing_csv",
                    "csv": row,
                    "bank_transaction_code": {"description": ING_CSV_PAYMENT_TYPES.get(row["Code"], row["Transaction type"])},
                    "creditor_account" if is_debit else "debtor_account": {"iban": row["Counterparty"]} if row["Counterparty"] else None,
                },
            }
        )
    add_history(database, "ing-csv", transactions)


def import_card(database, rows, filename):
    number_match = CARD_ACCOUNT_NUMBER.search(filename)
    account = {"id": f"ing-card-{number_match.group(1) if number_match else 'unknown'}", "bank": "ING", "name": "Credit card"}
    transactions = []
    for row in rows:
        amount_cents = to_cents(row["Amount (EUR)"].replace(",", "."))
        transactions.append(
            {
                "booking_date": row["Date"],
                "cents": -amount_cents if row["Debit/credit"] == "Debit" else amount_cents,
                "currency": "EUR",
                "counterparty": row["Name / Description"].strip(),
                "description": row["Notifications"],
                "raw": {"source": "ing_card_csv", "csv": row, "bank_transaction_code": {"description": row["Transaction type"]}},
            }
        )
    add_card_transactions(database, account, "ing-card-csv", transactions)


IMPORTERS = [
    Importer(
        name="ING account history",
        kind=HISTORY,
        how_to='Mijn ING: Service, "Af- en bijschrijvingen downloaden", pick the account, the earliest "Van datum" and comma-separated CSV (English column names).',
        delimiter=",",
        columns=frozenset({"Date", "Name / Description", "Account", "Counterparty", "Code", "Debit/credit", "Amount (EUR)", "Transaction type", "Notifications"}),
        run=import_history,
    ),
    Importer(
        name="ING credit card",
        kind=CARD,
        how_to="Mijn ING: the credit card, download transactions (semicolon CSV, English column names).",
        delimiter=";",
        columns=frozenset({"Date", "Name / Description", "Transaction type", "Debit/credit", "Amount (EUR)", "Notifications", "Card number"}),
        run=import_card,
    ),
]
