import json
import sys
import time
from datetime import date

import requests

from finance_forecast.database import to_cents

TRADING212_API = "https://live.trading212.com"
TRADING212_FIRST_PAGE = "/api/v0/equity/history/transactions?limit=50"
TRADING212_FIRST_ORDERS_PAGE = "/api/v0/equity/history/orders?limit=50"
TRADING212_FIRST_DIVIDENDS_PAGE = "/api/v0/history/dividends?limit=50"


def trading212_request(config, path):
    while True:
        response = requests.get(
            TRADING212_API + path,
            auth=(config["trading212_api_key"], config["trading212_api_secret"]),
            timeout=60,
        )
        if response.status_code != 429:
            break
        time.sleep(max(1, int(response.headers.get("x-ratelimit-reset", time.time() + 10)) - time.time()))
    if not response.ok:
        sys.exit(f"Trading 212 {path} failed ({response.status_code}): {response.text}")
    return response.json()


def sync_trading212(config, database):
    database.execute(
        "INSERT OR IGNORE INTO accounts (id, source, bank, name) VALUES ('trading212', 'trading212', 'Trading 212', 'Invest')"
    )
    known_ids = {row[0] for row in database.execute("SELECT id FROM transactions WHERE account_id = 'trading212'")}
    path = TRADING212_FIRST_PAGE
    new_count = 0
    while path:
        page = trading212_request(config, path)
        new_items = [item for item in page["items"] if item["reference"] not in known_ids]
        for item in new_items:
            database.execute(
                "INSERT INTO transactions VALUES (?, 'trading212', ?, ?, ?, NULL, ?, ?)",
                (
                    item["reference"],
                    item["dateTime"][:10],
                    to_cents(item["amount"]),
                    item["currency"],
                    item["type"],
                    json.dumps(item, sort_keys=True),
                ),
            )
        new_count += len(new_items)
        if len(new_items) < len(page["items"]):
            break
        path = page.get("nextPagePath")
    known_fills = {row[0] for row in database.execute("SELECT id FROM trading212_fills")}
    path = TRADING212_FIRST_ORDERS_PAGE
    new_fills = 0
    while path:
        page = trading212_request(config, path)
        filled = [item for item in page["items"] if item.get("fill")]
        new_items = [item for item in filled if str(item["fill"]["id"]) not in known_fills]
        for item in new_items:
            quantity = abs(item["fill"]["quantity"])
            database.execute(
                "INSERT INTO trading212_fills VALUES (?, ?, ?, ?, ?)",
                (
                    str(item["fill"]["id"]),
                    item["order"]["ticker"],
                    -quantity if item["order"]["side"] == "SELL" else quantity,
                    item["fill"]["filledAt"],
                    json.dumps(item, sort_keys=True),
                ),
            )
        new_fills += len(new_items)
        if len(new_items) < len(filled):
            break
        path = page.get("nextPagePath")
    known_dividends = {row[0] for row in database.execute("SELECT reference FROM trading212_dividends")}
    path = TRADING212_FIRST_DIVIDENDS_PAGE
    new_dividends = 0
    while path:
        page = trading212_request(config, path)
        new_items = [item for item in page["items"] if item["reference"] not in known_dividends]
        for item in new_items:
            database.execute(
                "INSERT INTO trading212_dividends VALUES (?, ?, ?, ?, ?)",
                (item["reference"], item["ticker"], to_cents(item["amountInEuro"]), item["paidOn"][:10], json.dumps(item, sort_keys=True)),
            )
        new_dividends += len(new_items)
        if len(new_items) < len(page["items"]):
            break
        path = page.get("nextPagePath")
    summary = trading212_request(config, "/api/v0/equity/account/summary")
    database.execute(
        "INSERT OR REPLACE INTO balances VALUES ('trading212', ?, ?, ?)",
        (date.today().isoformat(), to_cents(summary["totalValue"]), summary["currency"]),
    )
    database.commit()
    print(
        f"Trading 212: {new_count} new transaction(s), {new_fills} new order fill(s), {new_dividends} new dividend(s), "
        f"value {summary['totalValue']:.2f}"
    )
