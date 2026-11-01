import hashlib
import json
import re
import sys
import time
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import jwt
import requests

from finance_forecast.config import CONFIG_DIR, is_set_up
from finance_forecast.database import to_cents

ENABLE_BANKING_API = "https://api.enablebanking.com"
DEFAULT_REDIRECT_URL = "https://localhost:8000/callback"
APPLICATION_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{8,64}$")
HISTORY_ON_FIRST_SYNC = timedelta(days=730)
OVERLAP_ON_NEXT_SYNC = timedelta(days=7)
CONSENT_WARNING = timedelta(days=14)


def enable_banking_request(config, method, path, **kwargs):
    if not is_set_up(config):
        sys.exit("Not set up yet: run ./start and follow the setup in the dashboard")
    now = int(time.time())
    token = jwt.encode(
        {"iss": "enablebanking.com", "aud": "api.enablebanking.com", "iat": now, "exp": now + 3600},
        Path(CONFIG_DIR, config["enable_banking_application_id"] + ".pem").read_text(encoding="utf-8"),
        algorithm="RS256",
        headers={"kid": config["enable_banking_application_id"]},
    )
    response = requests.request(
        method, ENABLE_BANKING_API + path, headers={"Authorization": f"Bearer {token}"}, timeout=60, **kwargs
    )
    if not response.ok:
        sys.exit(f"Enable Banking {method} {path} failed ({response.status_code}): {response.text}")
    return response.json()


def list_banks(config, country):
    return enable_banking_request(config, "GET", "/aspsps", params={"country": country, "psu_type": "personal"})["aspsps"]


def start_login(config, bank, country):
    aspsps = list_banks(config, country)
    matches = [aspsp for aspsp in aspsps if aspsp["name"].lower() == bank.lower()]
    if not matches:
        names = sorted(aspsp["name"] for aspsp in aspsps if bank.lower() in aspsp["name"].lower())
        sys.exit(f"No bank named {bank!r} in {country}. Similar: {', '.join(names) or 'none'}")
    aspsp = matches[0]
    valid_until = datetime.now(timezone.utc) + timedelta(seconds=aspsp["maximum_consent_validity"])
    authorization = enable_banking_request(
        config,
        "POST",
        "/auth",
        json={
            "access": {"valid_until": valid_until.isoformat()},
            "aspsp": {"name": aspsp["name"], "country": aspsp["country"]},
            "state": aspsp["name"],
            "redirect_url": config["redirect_url"],
            "psu_type": "personal",
        },
    )
    return {"bank": aspsp["name"], "url": authorization["url"], "valid_until": valid_until.date().isoformat()}


def connect(config, bank, country):
    login = start_login(config, bank, country)
    print(f"Log in to {login['bank']} here, consent runs until {login['valid_until']}:\n\n  {login['url']}\n")
    print("The page you land on afterwards won't load. Copy its full address and run:\n")
    print("  finance-forecast finish 'PASTE_THE_ADDRESS_HERE'")


def finish(config, database, redirect_url):
    query = urllib.parse.parse_qs(urllib.parse.urlparse(redirect_url).query)
    if "code" not in query:
        sys.exit(f"No code in that address. The bank said: {query.get('error_description', query)}")
    session = enable_banking_request(config, "POST", "/sessions", json={"code": query["code"][0]})
    connected = []
    for account in session["accounts"]:
        iban = account.get("account_id", {}).get("iban")
        known = database.execute(
            "SELECT id FROM accounts WHERE source = 'enable_banking' AND iban = ? AND id != ?", (iban, account["uid"])
        ).fetchone() if iban else None
        account_id = known["id"] if known else account["uid"]
        database.execute(
            "INSERT OR REPLACE INTO accounts (id, source, bank, name, iban, currency, session_id, consent_valid_until, api_uid) "
            "VALUES (?, 'enable_banking', ?, ?, ?, ?, ?, ?, ?)",
            (
                account_id,
                session["aspsp"]["name"],
                account.get("name") or account.get("product"),
                iban,
                account.get("currency"),
                session["session_id"],
                session["access"]["valid_until"],
                account["uid"],
            ),
        )
        connected.append(account_id)
    database.commit()
    print(f"Connected {len(session['accounts'])} account(s) at {session['aspsp']['name']}.")
    for account_id in connected:
        sync_bank_account(config, database, database.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone())


def first_date_to_fetch(database, account_id):
    latest = database.execute("SELECT MAX(booking_date) FROM transactions WHERE account_id = ?", (account_id,)).fetchone()[0]
    if latest is None:
        return date.today() - HISTORY_ON_FIRST_SYNC
    return date.fromisoformat(latest) - OVERLAP_ON_NEXT_SYNC


def sync_bank_account(config, database, account):
    consent_ends = datetime.fromisoformat(account["consent_valid_until"])
    if consent_ends < datetime.now(timezone.utc):
        print(f"{account['bank']} {account['name']}: consent ended {consent_ends:%Y-%m-%d}, run: finance-forecast connect {account['bank']}")
        return
    if consent_ends - datetime.now(timezone.utc) < CONSENT_WARNING:
        print(f"{account['bank']} {account['name']}: consent ends {consent_ends:%Y-%m-%d}, renew with: finance-forecast connect {account['bank']}")

    params = {"date_from": first_date_to_fetch(database, account["id"]).isoformat(), "transaction_status": "BOOK"}
    count_before = database.execute("SELECT COUNT(*) FROM transactions WHERE account_id = ?", (account["id"],)).fetchone()[0]
    while True:
        page = enable_banking_request(config, "GET", f"/accounts/{account['api_uid'] or account['id']}/transactions", params=params)
        for transaction in page["transactions"]:
            is_debit = transaction["credit_debit_indicator"] == "DBIT"
            counterparty = transaction.get("creditor" if is_debit else "debtor") or {}
            amount_cents = to_cents(transaction["transaction_amount"]["amount"])
            raw = json.dumps(transaction, sort_keys=True)
            database.execute(
                "INSERT OR REPLACE INTO transactions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    transaction.get("entry_reference") or transaction.get("transaction_id") or hashlib.sha256(raw.encode()).hexdigest(),
                    account["id"],
                    transaction.get("booking_date") or transaction.get("value_date"),
                    -amount_cents if is_debit else amount_cents,
                    transaction["transaction_amount"]["currency"],
                    counterparty.get("name"),
                    " ".join(transaction.get("remittance_information") or []),
                    raw,
                ),
            )
        if not page.get("continuation_key"):
            break
        params["continuation_key"] = page["continuation_key"]

    balances = enable_banking_request(config, "GET", f"/accounts/{account['api_uid'] or account['id']}/balances")["balances"]
    if balances:
        balance = balances[0]["balance_amount"]
        database.execute(
            "INSERT OR REPLACE INTO balances VALUES (?, ?, ?, ?)",
            (account["id"], date.today().isoformat(), to_cents(balance["amount"]), balance["currency"]),
        )
    database.commit()
    new_count = database.execute("SELECT COUNT(*) FROM transactions WHERE account_id = ?", (account["id"],)).fetchone()[0] - count_before
    print(f"{account['bank']} {account['name']}: {new_count} new transaction(s)")
