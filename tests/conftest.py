import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

TEST_HOME = tempfile.mkdtemp(prefix="finance-forecast-tests-")
os.environ["FINANCE_FORECAST_HOME"] = TEST_HOME
PROJECT = Path(__file__).resolve().parent.parent

from finance_forecast.database import SCHEMA, open_database


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(TEST_HOME, ignore_errors=True)


@pytest.fixture
def database():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(SCHEMA)
    return connection


@pytest.fixture(scope="session")
def demo():
    subprocess.run([sys.executable, str(PROJECT / "demo" / "make-demo-data"), TEST_HOME], check=True, capture_output=True)
    return open_database()
