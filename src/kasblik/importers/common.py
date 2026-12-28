import csv
import hashlib
import json
import sys
from dataclasses import dataclass
from typing import Callable

HISTORY = "history"
CARD = "card"


@dataclass(frozen=True)
class Importer:
    name: str
    kind: str
    how_to: str
    delimiter: str
    columns: frozenset
    run: Callable

    def matches(self, first_line):
        header = next(csv.reader([first_line], delimiter=self.delimiter), [])
        return self.columns <= {column.strip() for column in header}


def with_ids(id_prefix, transactions):
    seen = {}
    for transaction in transactions:
        raw = json.dumps(transaction["raw"], sort_keys=True)
        if "reference" in transaction:
            yield f"{id_prefix}-{transaction['reference']}", transaction, raw
            continue
        row_hash = hashlib.sha256(raw.encode()).hexdigest()
        seen[row_hash] = seen.get(row_hash, 0) + 1
        yield f"{id_prefix}-{row_hash}-{seen[row_hash]}", transaction, raw


def insert(database, transaction_id, account_id, transaction, raw):
    return database.execute(
        "INSERT OR IGNORE INTO transactions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            transaction_id,
            account_id,
            transaction["booking_date"],
            transaction["cents"],
            transaction["currency"],
            transaction["counterparty"],
            transaction["description"],
            raw,
        ),
    ).rowcount


def add_history(database, id_prefix, transactions):
    first_synced = dict(
        database.execute(
            "SELECT a.iban, MIN(t.booking_date) FROM accounts a JOIN transactions t ON t.account_id = a.id "
            "WHERE a.iban IS NOT NULL AND json_extract(t.raw, '$.source') IS NULL GROUP BY a.iban"
        ).fetchall()
    )
    account_ids = dict(database.execute("SELECT iban, id FROM accounts WHERE iban IS NOT NULL").fetchall())
    imported = skipped = 0
    for transaction_id, transaction, raw in with_ids(id_prefix, transactions):
        iban = transaction["iban"]
        if iban not in account_ids:
            sys.exit(f"{iban} is not a connected account, connect it first so the import knows where it belongs")
        if iban not in first_synced:
            sys.exit(f"{iban} has nothing synced yet, sync first so the import knows where the bank's own history starts")
        if transaction["booking_date"] >= first_synced[iban]:
            skipped += 1
            continue
        imported += insert(database, transaction_id, account_ids[iban], transaction, raw)
    database.commit()
    print(f"Imported {imported} transaction(s), skipped {skipped} the bank connection already has, {len(transactions) - imported - skipped} already imported")


def add_savings(database, account, id_prefix):
    transactions, balance = account["transactions"], account["balance"]
    database.execute(
        "INSERT OR IGNORE INTO accounts (id, source, bank, name, iban, currency) VALUES (?, 'savings', ?, 'Savings account', ?, ?)",
        (account["id"], account["bank"], account["iban"], account["currency"]),
    )
    imported = sum(insert(database, transaction_id, account["id"], transaction, raw) for transaction_id, transaction, raw in with_ids(id_prefix, transactions))
    database.execute("INSERT OR REPLACE INTO balances VALUES (?, ?, ?, ?)", (account["id"], balance["date"], balance["cents"], account["currency"]))
    database.commit()
    dates = [transaction["booking_date"] for transaction in transactions]
    print(f"Savings: imported {imported} transaction(s) from {min(dates)} to {max(dates)}, {len(transactions) - imported} already imported")


def add_card_transactions(database, account, id_prefix, transactions):
    database.execute("INSERT OR IGNORE INTO accounts (id, source, bank, name) VALUES (?, 'card', ?, ?)", (account["id"], account["bank"], account["name"]))
    imported = sum(insert(database, transaction_id, account["id"], transaction, raw) for transaction_id, transaction, raw in with_ids(id_prefix, transactions))
    database.commit()
    dates = sorted(transaction["booking_date"] for transaction in transactions)
    print(f"Credit card: imported {imported} transaction(s) from {dates[0]} to {dates[-1]}, {len(transactions) - imported} already imported")
