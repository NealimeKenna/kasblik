from datetime import datetime, timedelta, timezone
from pathlib import Path

from kasblik.config import LAST_SYNC
from kasblik.enable_banking import sync_bank_account
from kasblik.investments.prices import sync_prices
from kasblik.investments.trading212 import sync_trading212

SYNC_ON_START_AFTER = timedelta(hours=12)


def sync(config, database):
    for account in database.execute("SELECT * FROM accounts WHERE source = 'enable_banking'").fetchall():
        sync_bank_account(config, database, account)
    Path(LAST_SYNC).write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
    if config.get("trading212_api_key"):
        sync_trading212(config, database)
    if config.get("tiingo_api_key"):
        sync_prices(config, database)


def last_sync_time(database):
    try:
        return datetime.fromisoformat(Path(LAST_SYNC).read_text(encoding="utf-8").strip())
    except FileNotFoundError:
        latest_balance = database.execute("SELECT MAX(date) FROM balances").fetchone()[0]
        return datetime.fromisoformat(latest_balance).replace(tzinfo=timezone.utc) if latest_balance else None
