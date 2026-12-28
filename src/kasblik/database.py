import os
import sqlite3
from decimal import Decimal

from kasblik.config import DATABASE

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    bank TEXT NOT NULL,
    name TEXT,
    iban TEXT,
    currency TEXT,
    session_id TEXT,
    consent_valid_until TEXT,
    api_uid TEXT
);
CREATE TABLE IF NOT EXISTS transactions (
    id TEXT NOT NULL,
    account_id TEXT NOT NULL REFERENCES accounts(id),
    booking_date TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    currency TEXT NOT NULL,
    counterparty TEXT,
    description TEXT,
    raw TEXT NOT NULL,
    PRIMARY KEY (account_id, id)
);
CREATE TABLE IF NOT EXISTS trading212_fills (
    id TEXT PRIMARY KEY,
    ticker TEXT NOT NULL,
    quantity REAL NOT NULL,
    filled_at TEXT NOT NULL,
    raw TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trading212_dividends (
    reference TEXT PRIMARY KEY,
    ticker TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    paid_on TEXT NOT NULL,
    raw TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS prices (
    ticker TEXT NOT NULL,
    date TEXT NOT NULL,
    close REAL NOT NULL,
    PRIMARY KEY (ticker, date)
);
CREATE TABLE IF NOT EXISTS usd_per_eur (
    date TEXT PRIMARY KEY,
    rate REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS balances (
    account_id TEXT NOT NULL REFERENCES accounts(id),
    date TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    currency TEXT NOT NULL,
    PRIMARY KEY (account_id, date)
);
CREATE TABLE IF NOT EXISTS categories (
    name TEXT PRIMARY KEY COLLATE NOCASE,
    description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS beneficiaries (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS beneficiary_identifiers (
    kind TEXT NOT NULL CHECK (kind IN ('name', 'account', 'pattern')),
    value TEXT NOT NULL,
    beneficiary_id INTEGER NOT NULL REFERENCES beneficiaries(id),
    PRIMARY KEY (kind, value)
);
CREATE TABLE IF NOT EXISTS beneficiary_description_rules (
    bank_name TEXT NOT NULL,
    description TEXT NOT NULL,
    beneficiary_id INTEGER NOT NULL REFERENCES beneficiaries(id),
    PRIMARY KEY (bank_name, description)
);
CREATE TABLE IF NOT EXISTS beneficiary_categories (
    beneficiary_id INTEGER NOT NULL REFERENCES beneficiaries(id),
    category_name TEXT NOT NULL COLLATE NOCASE REFERENCES categories(name),
    PRIMARY KEY (beneficiary_id, category_name)
);
"""


def open_database():
    os.makedirs(os.path.dirname(DATABASE), mode=0o700, exist_ok=True)
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    account_columns = {row["name"] for row in connection.execute("PRAGMA table_info(accounts)")}
    if "api_uid" not in account_columns:
        connection.execute("ALTER TABLE accounts ADD COLUMN api_uid TEXT")
    return connection


def to_cents(amount):
    return int(Decimal(str(amount)) * 100)
