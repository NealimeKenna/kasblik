import json
from datetime import date, timedelta

from kasblik.banks import CARD_BILL, CARD_PAYMENT_CODES, card_payment_code
from kasblik.dates import add_months, month_start

CARD_REPAYMENT_TYPE = "Payment"
REPAYMENT_BOOKING_DELAY = timedelta(days=3)


def itemised_card_ids(database):
    return {row["id"] for row in database.execute("SELECT id, bank FROM accounts WHERE source = 'card'") if row["bank"] in CARD_PAYMENT_CODES}


def unpaid_cents(rows):
    first_settlement = next((row for row in rows if row["is_settlement"]), None)
    paid_before_file = 0
    if first_settlement:
        spent_before = -sum(row["cents"] for row in rows if row["date"] < first_settlement["date"])
        paid_before_file = max(0, first_settlement["cents"] - spent_before)
    return max(0, paid_before_file - sum(row["cents"] for row in rows))


def settle_cards(database, today):
    cards = {}
    for account_id in itemised_card_ids(database):
        rows = []
        for row in database.execute("SELECT booking_date, amount_cents, raw FROM transactions WHERE account_id = ? ORDER BY booking_date", (account_id,)):
            raw = json.loads(row["raw"])
            is_repayment = raw["bank_transaction_code"]["description"] == CARD_REPAYMENT_TYPE
            rows.append({"date": date.fromisoformat(row["booking_date"]), "cents": row["amount_cents"], "is_repayment": is_repayment, "is_settlement": raw["is_settlement"]})
        cards[account_id] = {
            "repayments": [row for row in rows if row["is_repayment"]],
            "last_date": rows[-1]["date"],
            "unpaid": unpaid_cents(rows),
        }

    counted_payments = {}
    last_bill = None
    for payment in database.execute(
        "SELECT t.*, a.bank FROM transactions t JOIN accounts a ON a.id = t.account_id "
        "WHERE a.source = 'enable_banking' AND t.amount_cents < 0 ORDER BY t.booking_date"
    ) if cards else []:
        code = card_payment_code(payment["bank"], json.loads(payment["raw"]).get("bank_transaction_code"))
        if code is None:
            continue
        paid_on, left = date.fromisoformat(payment["booking_date"]), -payment["amount_cents"]
        if code == CARD_BILL:
            last_bill = paid_on
        for card in cards.values():
            repayment = next(
                (row for row in card["repayments"] if row["cents"] == left and timedelta(0) <= row["date"] - paid_on <= REPAYMENT_BOOKING_DELAY), None
            )
            if repayment:
                card["repayments"].remove(repayment)
                left = 0
                break
        for card in cards.values():
            if left and paid_on >= card["last_date"]:
                explained = min(left, card["unpaid"])
                card["unpaid"] -= explained
                left -= explained
        counted_payments[f"{payment['account_id']}:{payment['id']}"] = -left

    due = month_start(today, 1)
    if last_bill:
        months = 1
        while (due := add_months(last_bill, months)) <= today:
            months += 1
    return {"counted_payments": counted_payments, "unpaid": sum(card["unpaid"] for card in cards.values()), "due": due}
