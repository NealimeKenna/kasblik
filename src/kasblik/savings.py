import json
from datetime import date, timedelta

TRANSFER_BOOKING_DELAY = timedelta(days=3)


def transfers_after_import(database):
    transfers = []
    for account in database.execute("SELECT id, iban FROM accounts WHERE source = 'savings'").fetchall():
        rows = database.execute("SELECT booking_date, amount_cents FROM transactions WHERE account_id = ?", (account["id"],)).fetchall()
        imported = [(date.fromisoformat(row["booking_date"]), row["amount_cents"]) for row in rows]
        count_from = max(day for day, _ in imported) - TRANSFER_BOOKING_DELAY
        for payment in database.execute(
            "SELECT t.booking_date, t.amount_cents, t.raw FROM transactions t JOIN accounts a ON a.id = t.account_id "
            "WHERE a.source = 'enable_banking' AND t.booking_date >= ? ORDER BY t.booking_date",
            ((count_from - TRANSFER_BOOKING_DELAY).isoformat(),),
        ):
            other_account = json.loads(payment["raw"]).get("creditor_account" if payment["amount_cents"] < 0 else "debtor_account") or {}
            if other_account.get("iban") != account["iban"]:
                continue
            paid_on, cents = date.fromisoformat(payment["booking_date"]), -payment["amount_cents"]
            same_transfer = min(
                (row for row in imported if row[1] == cents and abs(row[0] - paid_on) <= TRANSFER_BOOKING_DELAY), key=lambda row: abs(row[0] - paid_on), default=None
            )
            if same_transfer:
                imported.remove(same_transfer)
            elif paid_on >= count_from:
                transfers.append({"account_id": account["id"], "booking_date": payment["booking_date"], "cents": cents})
    return transfers


def savings_balances(database):
    balances = dict(
        database.execute(
            "SELECT b.account_id, b.amount_cents FROM balances b JOIN accounts a ON a.id = b.account_id "
            "WHERE a.source = 'savings' AND b.date = (SELECT MAX(date) FROM balances WHERE account_id = b.account_id)"
        ).fetchall()
    )
    for transfer in transfers_after_import(database):
        balances[transfer["account_id"]] += transfer["cents"]
    return balances
