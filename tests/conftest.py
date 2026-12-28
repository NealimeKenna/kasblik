import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

TEST_HOME = tempfile.mkdtemp(prefix="kasblik-tests-")
os.environ["KASBLIK_HOME"] = TEST_HOME
PROJECT = Path(__file__).resolve().parent.parent

from kasblik.database import SCHEMA, open_database


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(TEST_HOME, ignore_errors=True)


@pytest.fixture
def database():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    return connection


def add_account(database, account_id, iban, name, source="enable_banking"):
    database.execute("INSERT INTO accounts (id, source, bank, name, iban) VALUES (?, ?, 'Test Bank', ?, ?)", (account_id, source, name, iban))


def add_transaction(database, account_id, day, cents, counterparty, raw=None, transaction_id=None, description=None):
    transaction_id = transaction_id or f"t{database.execute('SELECT COUNT(*) FROM transactions').fetchone()[0]}"
    database.execute(
        "INSERT INTO transactions VALUES (?, ?, ?, ?, 'EUR', ?, ?, ?)",
        (transaction_id, account_id, day, cents, counterparty, description, json.dumps(raw or {})),
    )


@pytest.fixture(scope="session")
def demo():
    subprocess.run([sys.executable, str(PROJECT / "demo" / "make-demo-data"), TEST_HOME], check=True, capture_output=True)
    return open_database()
