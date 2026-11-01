import csv
import hashlib
import json
import re
import sys

from finance_forecast.database import to_cents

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


def import_ing_card_csv(database, file, filename):
    rows = list(csv.DictReader(file, delimiter=";"))
    number_match = CARD_ACCOUNT_NUMBER.search(filename)
    account_id = f"ing-card-{number_match.group(1) if number_match else 'unknown'}"
    database.execute(
        "INSERT OR IGNORE INTO accounts (id, source, bank, name) VALUES (?, 'card', 'ING', 'Credit card')",
        (account_id,),
    )
    imported = 0
    seen = {}
    for row in rows:
        is_debit = row["Debit/credit"] == "Debit"
        amount_cents = to_cents(row["Amount (EUR)"].replace(",", "."))
        transaction = {"source": "ing_card_csv", "csv": row, "bank_transaction_code": {"description": row["Transaction type"]}}
        raw = json.dumps(transaction, sort_keys=True)
        row_hash = hashlib.sha256(raw.encode()).hexdigest()
        seen[row_hash] = seen.get(row_hash, 0) + 1
        cursor = database.execute(
            "INSERT OR IGNORE INTO transactions VALUES (?, ?, ?, ?, 'EUR', ?, ?, ?)",
            (
                f"ing-card-csv-{row_hash}-{seen[row_hash]}",
                account_id,
                row["Date"],
                -amount_cents if is_debit else amount_cents,
                row["Name / Description"].strip(),
                row["Notifications"],
                raw,
            ),
        )
        imported += cursor.rowcount
    database.commit()
    dates = sorted(row["Date"] for row in rows)
    print(f"Credit card: imported {imported} transaction(s) from {dates[0]} to {dates[-1]}, {len(rows) - imported} already imported")


def import_ing_csv(database, file):
    rows = list(csv.DictReader(file))
    first_synced = dict(
        database.execute(
            "SELECT a.iban, MIN(t.booking_date) FROM accounts a JOIN transactions t ON t.account_id = a.id "
            "WHERE a.iban IS NOT NULL AND t.id NOT LIKE 'ing-csv-%' GROUP BY a.iban"
        ).fetchall()
    )
    account_ids = dict(database.execute("SELECT iban, id FROM accounts WHERE iban IS NOT NULL").fetchall())
    imported = skipped = 0
    seen = {}
    for row in rows:
        iban = row["Account"]
        if iban not in account_ids:
            sys.exit(f"{iban} is not a connected account, connect it first so the import knows where it belongs")
        booking_date = f"{row['Date'][:4]}-{row['Date'][4:6]}-{row['Date'][6:]}"
        if booking_date >= first_synced[iban]:
            skipped += 1
            continue
        is_debit = row["Debit/credit"] == "Debit"
        amount_cents = to_cents(row["Amount (EUR)"].replace(".", "").replace(",", "."))
        transaction = {
            "source": "ing_csv",
            "csv": row,
            "bank_transaction_code": {"description": ING_CSV_PAYMENT_TYPES.get(row["Code"], row["Transaction type"])},
            "creditor_account" if is_debit else "debtor_account": {"iban": row["Counterparty"]} if row["Counterparty"] else None,
        }
        raw = json.dumps(transaction, sort_keys=True)
        row_hash = hashlib.sha256(raw.encode()).hexdigest()
        seen[row_hash] = seen.get(row_hash, 0) + 1
        cursor = database.execute(
            "INSERT OR IGNORE INTO transactions VALUES (?, ?, ?, ?, 'EUR', ?, ?, ?)",
            (
                f"ing-csv-{row_hash}-{seen[row_hash]}",
                account_ids[iban],
                booking_date,
                -amount_cents if is_debit else amount_cents,
                row["Name / Description"].strip(),
                row["Notifications"],
                raw,
            ),
        )
        imported += cursor.rowcount
    database.commit()
    print(f"Imported {imported} transaction(s), skipped {skipped} the bank connection already has, {len(rows) - imported - skipped} already imported")
