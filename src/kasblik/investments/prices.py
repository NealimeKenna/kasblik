import csv
import io
import sys
from datetime import date, timedelta

import requests

TIINGO_API = "https://api.tiingo.com/tiingo/daily"
TIINGO_TICKER_SUFFIX = "_US_EQ"
TIINGO_RENAMED = {"FB": "META"}
ECB_USD_PER_EUR = "https://data-api.ecb.europa.eu/service/data/EXR/D.USD.EUR.SP00.A"


def tiingo_symbol(trading212_ticker):
    symbol = trading212_ticker.removesuffix(TIINGO_TICKER_SUFFIX).replace(".", "-")
    return TIINGO_RENAMED.get(symbol, symbol)


def sync_prices(config, database):
    first_fills = database.execute(
        "SELECT ticker, MIN(filled_at) FROM trading212_fills WHERE ticker LIKE ? GROUP BY ticker", (f"%{TIINGO_TICKER_SUFFIX}",)
    ).fetchall()
    latest_prices = dict(database.execute("SELECT ticker, MAX(date) FROM prices GROUP BY ticker").fetchall())
    yesterday = date.today() - timedelta(days=1)
    outdated = [
        (ticker, first_fill[:10] if ticker not in latest_prices else (date.fromisoformat(latest_prices[ticker]) + timedelta(days=1)).isoformat())
        for ticker, first_fill in first_fills
        if ticker not in latest_prices or date.fromisoformat(latest_prices[ticker]) < yesterday - timedelta(days=3)
    ]
    fetched = 0
    for ticker, start in outdated:
        response = requests.get(
            f"{TIINGO_API}/{tiingo_symbol(ticker)}/prices",
            params={"startDate": start, "resampleFreq": "daily"},
            headers={"Authorization": f"Token {config['tiingo_api_key']}"},
            timeout=60,
        )
        if response.status_code == 429:
            print(f"Prices: Tiingo's hourly limit reached, {len(outdated) - fetched} stock(s) left. Run sync again in an hour.")
            break
        if response.status_code == 404:
            print(f"Prices: Tiingo doesn't know {tiingo_symbol(ticker)} ({ticker}), its value is left out")
            fetched += 1
            continue
        if not response.ok:
            sys.exit(f"Tiingo {ticker} failed ({response.status_code}): {response.text}")
        database.executemany(
            "INSERT OR REPLACE INTO prices VALUES (?, ?, ?)",
            [(ticker, day["date"][:10], day["close"]) for day in response.json()],
        )
        database.commit()
        fetched += 1
    else:
        print(f"Prices: {fetched} stock(s) updated")

    latest_rate = database.execute("SELECT MAX(date) FROM usd_per_eur").fetchone()[0]
    first_fill = database.execute("SELECT MIN(filled_at) FROM trading212_fills").fetchone()[0][:10]
    response = requests.get(
        ECB_USD_PER_EUR,
        params={"startPeriod": latest_rate or first_fill, "format": "csvdata"},
        timeout=60,
    )
    if not response.ok:
        sys.exit(f"ECB exchange rates failed ({response.status_code}): {response.text}")
    rows = list(csv.DictReader(io.StringIO(response.text)))
    database.executemany("INSERT OR REPLACE INTO usd_per_eur VALUES (?, ?)", [(row["TIME_PERIOD"], float(row["OBS_VALUE"])) for row in rows])
    database.commit()
