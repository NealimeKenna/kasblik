import json
import re
from datetime import date, timedelta

from finance_forecast.dates import month_start
from finance_forecast.payment_kinds import NEVER_RECURRING_KINDS, SHOP_MINIMUM_PAYMENTS, TRANSFER, payment_kind

OWN_ACCOUNT_NAMES = ("trading 212",)
TRADING212_DEPOSIT = "Trading 212 deposit"
CARD_BILL_WORDS = ("creditcard", "credit card")
CARD_REPAYMENT_TYPE = "Payment"
CARD_POSTING_DELAY = timedelta(days=2)
BANK_DEPOSIT_MATCH = timedelta(days=5)
ING_DESCRIPTION_DATES = re.compile(r"\s(?:\d{1,2} [a-z]{3} t/m|Periode|ZIE REKENINGOVERZICHT|Valutadatum)\b.*", re.IGNORECASE | re.DOTALL)


def load_cash_flows(database):
    own_ibans = {row[0] for row in database.execute("SELECT iban FROM accounts WHERE iban IS NOT NULL")}
    own_names = {row[0].lower() for row in database.execute("SELECT name FROM accounts WHERE name IS NOT NULL")}
    cash_flows = []
    for row in database.execute("SELECT t.*, a.source FROM transactions t JOIN accounts a ON a.id = t.account_id WHERE a.source != 'card'"):
        transaction = json.loads(row["raw"])
        if row["source"] == "trading212":
            if transaction["type"] != "DEPOSIT":
                continue
            party = TRADING212_DEPOSIT
            kind = TRANSFER
            has_counterparty_account = True
        else:
            other_account = transaction.get("creditor_account" if row["amount_cents"] < 0 else "debtor_account") or {}
            party = row["counterparty"] or ING_DESCRIPTION_DATES.sub("", row["description"] or "").strip() or "unknown"
            is_own_account = other_account.get("iban") in own_ibans or party.lower() in own_names
            if is_own_account or any(name in party.lower() for name in OWN_ACCOUNT_NAMES):
                continue
            kind = payment_kind(transaction.get("bank_transaction_code"))
            has_counterparty_account = bool(other_account.get("iban"))
        cash_flows.append(
            {
                "id": f"{row['account_id']}:{row['id']}",
                "date": date.fromisoformat(row["booking_date"]),
                "account_id": row["account_id"],
                "cents": -row["amount_cents"] if party == TRADING212_DEPOSIT else row["amount_cents"],
                "party": party,
                "description": row["description"] or "",
                "payment_kind": kind,
                "has_counterparty_account": has_counterparty_account,
            }
        )

    shop_amounts = {}
    for cash_flow in cash_flows:
        if cash_flow["payment_kind"] is None and not cash_flow["has_counterparty_account"] and cash_flow["cents"] < 0:
            shop_amounts.setdefault(cash_flow["party"].lower(), []).append(cash_flow["cents"])
    shops = {party for party, amounts in shop_amounts.items() if len(amounts) >= SHOP_MINIMUM_PAYMENTS and len(set(amounts)) > len(amounts) / 2}
    for cash_flow in cash_flows:
        cash_flow["can_recur"] = cash_flow["payment_kind"] not in NEVER_RECURRING_KINDS and cash_flow["party"].lower() not in shops

    bank_payments_to_trading212 = [
        (date.fromisoformat(booking_date), -cents)
        for booking_date, cents in database.execute(
            "SELECT t.booking_date, t.amount_cents FROM transactions t JOIN accounts a ON a.id = t.account_id "
            "WHERE a.source = 'enable_banking' AND t.amount_cents < 0 "
            "AND lower(coalesce(t.counterparty, '') || ' ' || coalesce(t.description, '')) LIKE '%trading 212%'"
        )
    ]
    card_deposits_per_statement = {}
    for cash_flow in cash_flows:
        if cash_flow["party"] != TRADING212_DEPOSIT:
            continue
        is_bank_paid = any(
            cents == -cash_flow["cents"] and abs(paid_on - cash_flow["date"]) <= BANK_DEPOSIT_MATCH for paid_on, cents in bank_payments_to_trading212
        )
        if not is_bank_paid:
            statement = month_start(cash_flow["date"] + CARD_POSTING_DELAY)
            card_deposits_per_statement[statement] = card_deposits_per_statement.get(statement, 0) + cash_flow["cents"]
    for cash_flow in cash_flows:
        if is_card_bill(cash_flow["party"] + " " + cash_flow["description"]) and cash_flow["cents"] < 0:
            card_deposits = card_deposits_per_statement.get(month_start(cash_flow["date"], -1), 0)
            cash_flow["cents"] = min(0, cash_flow["cents"] - card_deposits)
    return cash_flows


def load_card_flows(database):
    return [
        {
            "id": f"{row['account_id']}:{row['id']}",
            "account_id": row["account_id"],
            "date": date.fromisoformat(row["booking_date"]),
            "cents": row["amount_cents"],
            "party": row["counterparty"],
            "description": row["description"] or "",
            "can_recur": True,
        }
        for row in database.execute(
            "SELECT t.* FROM transactions t JOIN accounts a ON a.id = t.account_id WHERE a.source = 'card' ORDER BY t.booking_date"
        )
        if json.loads(row["raw"])["bank_transaction_code"]["description"] != CARD_REPAYMENT_TYPE
        and not any(name in row["counterparty"].lower() for name in OWN_ACCOUNT_NAMES)
    ]


def is_card_bill(text):
    return any(word in text.lower() for word in CARD_BILL_WORDS)
