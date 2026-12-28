from datetime import date

from kasblik.model import build_model
from kasblik.savings import savings_balances
from kasblik.timeline import build_timeline

TIMELINE_GRANULARITIES = ("day", "week", "month")
TIMELINE_MAX_DAYS = 7320
WHAT_IF_MAX_DEPOSIT = 1_000_000


def accounts_overview(database):
    savings = savings_balances(database)
    return [
        {
            "source": account["source"],
            "bank": account["bank"],
            "name": account["name"],
            "iban": account["iban"],
            "consent_valid_until": account["consent_valid_until"],
            "balance": savings.get(account["id"], account["balance"]),
            "last_transaction": account["last_transaction"],
        }
        for account in database.execute(
            "SELECT a.*, (SELECT amount_cents FROM balances WHERE account_id = a.id ORDER BY date DESC LIMIT 1) AS balance, "
            "(SELECT MAX(booking_date) FROM transactions WHERE account_id = a.id) AS last_transaction "
            "FROM accounts a ORDER BY a.bank, a.name"
        )
    ]


def checked_deposit(cents):
    if not 0 <= cents <= WHAT_IF_MAX_DEPOSIT:
        raise ValueError(f"deposit must be 0 to {WHAT_IF_MAX_DEPOSIT} cents")
    return cents


def timeline(database, start, end, granularity, monthly_deposit=None):
    if granularity not in TIMELINE_GRANULARITIES or not start <= end or (end - start).days > TIMELINE_MAX_DAYS:
        raise ValueError(f"use from <= to, at most {TIMELINE_MAX_DAYS} days, granularity one of {', '.join(TIMELINE_GRANULARITIES)}")
    return build_timeline(database, build_model(database, date.today(), monthly_deposit), start, end, granularity)
