import re
import sys

from kasblik.database import to_cents
from kasblik.importers.common import CARD, HISTORY, Importer, add_card_transactions, add_savings

STATEMENT_SETTLEMENT = re.compile(r"verrekening vorig overzicht", re.IGNORECASE)
CARD_TOP_UP = re.compile(r"naar creditcard", re.IGNORECASE)
COLUMN_PADDING = re.compile(r"\s{2,}")


def cents(amount):
    return to_cents(amount.replace(".", "").replace(",", "."))


def import_savings(database, rows, filename):
    connected = {row[0] for row in database.execute("SELECT iban FROM accounts WHERE source = 'enable_banking'")}
    accounts = {}
    for row in sorted(rows, key=lambda row: int(row["Volgnr"])):
        if row["IBAN/BBAN"] in connected:
            sys.exit(f"{row['IBAN/BBAN']} is already connected through the bank, this import is for savings accounts that aren't")
        amount_cents = cents(row["Bedrag"])
        other_account = row["Tegenrekening IBAN/BBAN"]
        account = accounts.setdefault(
            row["IBAN/BBAN"], {"id": f"rabobank-savings-{row['IBAN/BBAN']}", "bank": "Rabobank", "iban": row["IBAN/BBAN"], "currency": row["Munt"], "transactions": []}
        )
        account["balance"] = {"date": row["Datum"], "cents": cents(row["Saldo na trn"])}
        account["transactions"].append(
            {
                "reference": row["Volgnr"],
                "booking_date": row["Datum"],
                "cents": amount_cents,
                "currency": row["Munt"],
                "counterparty": row["Naam tegenpartij"].strip() or None,
                "description": " ".join(row["Omschrijving-1"].split()),
                "raw": {
                    "source": "rabobank_savings_csv",
                    "csv": row,
                    "creditor_account" if amount_cents < 0 else "debtor_account": {"iban": other_account} if other_account else None,
                },
            }
        )
    for account in accounts.values():
        add_savings(database, account, "rabobank-savings-csv")


def import_card(database, rows, filename):
    cards = {}
    for row in rows:
        description = row["Omschrijving"].strip()
        amount_cents = cents(row["Bedrag"])
        is_settlement = bool(STATEMENT_SETTLEMENT.search(description))
        is_repayment = is_settlement or (amount_cents > 0 and bool(CARD_TOP_UP.search(description)))
        cards.setdefault(row["Creditcard Nummer"], []).append(
            {
                "reference": row["Transactiereferentie"],
                "booking_date": row["Datum"],
                "cents": amount_cents,
                "currency": row["Munt"],
                "counterparty": COLUMN_PADDING.split(description)[0],
                "description": description,
                "raw": {
                    "source": "rabobank_card_csv",
                    "csv": row,
                    "is_settlement": is_settlement,
                    "bank_transaction_code": {"description": "Payment" if is_repayment else "Purchase"},
                },
            }
        )
    for number, transactions in cards.items():
        add_card_transactions(database, {"id": f"rabobank-card-{number}", "bank": "Rabobank", "name": "Credit card"}, "rabobank-card-csv", transactions)


IMPORTERS = [
    Importer(
        name="Rabobank savings account",
        kind=HISTORY,
        how_to="Rabobank website: download transactions of the savings account as CSV, from the earliest date. This adds the account with its balance; import a newer download now and then for the interest.",
        delimiter=",",
        columns=frozenset({"IBAN/BBAN", "Munt", "Volgnr", "Datum", "Bedrag", "Saldo na trn", "Tegenrekening IBAN/BBAN", "Naam tegenpartij", "Omschrijving-1"}),
        run=import_savings,
    ),
    Importer(
        name="Rabobank credit card",
        kind=CARD,
        how_to="Rabobank website: the credit card, download transactions as CSV. Purchases then count as spending instead of the card bill and top-ups.",
        delimiter=",",
        columns=frozenset({"Tegenrekening IBAN", "Munt", "Creditcard Nummer", "Transactiereferentie", "Datum", "Bedrag", "Omschrijving"}),
        run=import_card,
    ),
]
