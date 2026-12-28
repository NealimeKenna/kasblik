import json
from datetime import date, timedelta

from kasblik.banks import clean_description
from kasblik.cards import CARD_REPAYMENT_TYPE, itemised_card_ids, settle_cards
from kasblik.dates import month_start
from kasblik.payment_kinds import NEVER_RECURRING_KINDS, SHOP_MINIMUM_PAYMENTS, TRANSFER, payment_kind

OWN_ACCOUNT_NAMES = ("trading 212",)
TRADING212_DEPOSIT = "Trading 212 deposit"
UNKNOWN_PARTY = "unknown"
CARD_BILL_WORDS = ("creditcard", "credit card")
CARD_POSTING_DELAY = timedelta(days=2)
BANK_DEPOSIT_MATCH = timedelta(days=5)


def load_cash_flows(database):
    own_ibans = {row[0] for row in database.execute("SELECT iban FROM accounts WHERE iban IS NOT NULL")}
    own_names = {row[0].lower() for row in database.execute("SELECT name FROM accounts WHERE name IS NOT NULL")}
    first_bank_day = database.execute(
        "SELECT MIN(t.booking_date) FROM transactions t JOIN accounts a ON a.id = t.account_id WHERE a.source = 'enable_banking'"
    ).fetchone()[0]
    itemised_cards = itemised_card_ids(database)
    counted_card_payments = settle_cards(database, date.today())["counted_payments"]
    cash_flows = []
    for row in database.execute("SELECT t.*, a.source, a.bank FROM transactions t JOIN accounts a ON a.id = t.account_id"):
        if row["source"] == "card" and row["account_id"] not in itemised_cards:
            continue
        if row["source"] in ("card", "savings") and first_bank_day and row["booking_date"] < first_bank_day:
            continue
        transaction = json.loads(row["raw"])
        cents = counted_card_payments.get(f"{row['account_id']}:{row['id']}", row["amount_cents"])
        if not cents and row["amount_cents"]:
            continue
        if row["source"] == "trading212":
            if transaction["type"] != "DEPOSIT":
                continue
            party = TRADING212_DEPOSIT
            kind = TRANSFER
            counterparty_account = None
            has_counterparty_account = True
        elif row["source"] == "card":
            party = row["counterparty"]
            is_repayment = transaction["bank_transaction_code"]["description"] == CARD_REPAYMENT_TYPE
            if is_repayment or any(name in party.lower() for name in OWN_ACCOUNT_NAMES):
                continue
            kind = None
            counterparty_account = None
            has_counterparty_account = False
        else:
            other_account = transaction.get("creditor_account" if row["amount_cents"] < 0 else "debtor_account") or {}
            party = row["counterparty"] or clean_description(row["bank"], row["description"] or "") or UNKNOWN_PARTY
            is_own_account = other_account.get("iban") in own_ibans or party.lower() in own_names
            if is_own_account or any(name in party.lower() for name in OWN_ACCOUNT_NAMES):
                continue
            kind = payment_kind(transaction.get("bank_transaction_code"))
            counterparty_account = other_account.get("iban") or None
            has_counterparty_account = bool(counterparty_account)
        cash_flows.append(
            {
                "id": f"{row['account_id']}:{row['id']}",
                "date": date.fromisoformat(row["booking_date"]),
                "account_id": row["account_id"],
                "cents": -cents if party == TRADING212_DEPOSIT else cents,
                "party": party,
                "description": row["description"] or "",
                "payment_kind": kind,
                "has_counterparty_account": has_counterparty_account,
                "counterparty_account": counterparty_account,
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
    itemised_cards = itemised_card_ids(database)
    return [
        {
            "id": f"{row['account_id']}:{row['id']}",
            "account_id": row["account_id"],
            "date": date.fromisoformat(row["booking_date"]),
            "cents": row["amount_cents"],
            "party": row["counterparty"],
            "description": row["description"] or "",
            "can_recur": True,
            "counterparty_account": None,
        }
        for row in database.execute(
            "SELECT t.* FROM transactions t JOIN accounts a ON a.id = t.account_id WHERE a.source = 'card' ORDER BY t.booking_date"
        )
        if row["account_id"] not in itemised_cards
        and json.loads(row["raw"])["bank_transaction_code"]["description"] != CARD_REPAYMENT_TYPE
        and not any(name in row["counterparty"].lower() for name in OWN_ACCOUNT_NAMES)
    ]


def is_card_bill(text):
    return any(word in text.lower() for word in CARD_BILL_WORDS)
