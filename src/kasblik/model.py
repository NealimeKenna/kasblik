import re
from datetime import date

from kasblik.cards import settle_cards
from kasblik.cash_flows import TRADING212_DEPOSIT, load_card_flows, load_cash_flows
from kasblik.config import ONE_TIME, load_budget, load_config, load_marked, load_planned, load_repeating, load_settings
from kasblik.dates import month_start
from kasblik.extra_pay import extra_pay
from kasblik.investments.returns import past_annual_return
from kasblik.one_offs import one_off_season
from kasblik.recurring import cadence_label, date_tolerance, find_recurring, next_date
from kasblik.region import country_of
from kasblik.savings import savings_balances, transfers_after_import

NAME_TITLES = re.compile(r"^(?:dhr|hr|mevr|mw|mr|mrs|ms|miss|dr|herr|frau|mme|mlle|sr|sra|srta|sig|sig\.ra)\.?\s+", re.IGNORECASE)
BUDGET_COMPARISON_MONTHS = 3


def matching_line(cash_flow, lines):
    text = f"{cash_flow['party']} {cash_flow['description']}".lower()
    return next(
        (
            index
            for index, line in enumerate(lines)
            if (line["cents"] < 0) == (cash_flow["cents"] < 0) and any(word in text for word in line["match"])
        ),
        None,
    )


def name_key(name):
    return re.sub(r"[^a-z]", "", NAME_TITLES.sub("", name.strip().lower()))


def household_keys(database):
    holder_lists = [row[0] for row in database.execute("SELECT name FROM accounts WHERE name LIKE '%,%'")]
    return {name_key(holder) for holders in holder_lists for holder in holders.split(",")}


def build_model(database, today, monthly_deposit=None):
    settings = load_settings()
    budget = load_budget()
    lines = budget["lines"]
    cash_flows = load_cash_flows(database)
    household = household_keys(database)
    one_time = load_marked(ONE_TIME)
    repeating = load_repeating()
    planned = load_planned()
    for cash_flow in cash_flows:
        text = f"{cash_flow['party']} {cash_flow['description']}".lower()
        cash_flow["planned"] = next(
            (
                index
                for index, purchase in enumerate(planned)
                if (purchase["cents"] < 0) == (cash_flow["cents"] < 0)
                and cash_flow["date"] >= date.fromisoformat(purchase["added"])
                and any(word in text for word in purchase["match"])
            ),
            None,
        )
        is_planned = settings["planned"] and cash_flow["planned"] is not None
        cash_flow["line"] = matching_line(cash_flow, lines) if settings["budget"] and not is_planned else None
        cash_flow["is_household"] = any(name_key(cash_flow["party"]).startswith(key) for key in household)
        cash_flow["is_one_time"] = cash_flow["id"] in one_time or is_planned
        cash_flow["repeat"] = repeating.get(cash_flow["id"])
    recurring = find_recurring(cash_flows, today, settings["varying_bills"])
    for cash_flow in cash_flows:
        is_detected = any(
            payment["is_active"] and payment["party"].lower() == cash_flow["party"].lower() and payment["cents"] == cash_flow["cents"] for payment in recurring
        )
        repeat = cash_flow["repeat"]
        if repeat and not is_detected:
            weeks = repeat["every"] if repeat["unit"] == "weeks" else None
            months = None if weeks else repeat["every"] * (12 if repeat["unit"] == "years" else 1)
            until = date.fromisoformat(repeat["until"]) if repeat["until"] else None
            recurring.append(
                {
                    "party": cash_flow["party"],
                    "period": f"{cadence_label(weeks, months)}, marked",
                    "weeks": weeks,
                    "months": months,
                    "until": until,
                    "cents": cash_flow["cents"],
                    "last_date": cash_flow["date"],
                    "is_active": today <= next_date(cash_flow["date"], weeks, months) + date_tolerance(months),
                    "line": cash_flow["line"],
                }
            )
    recurring_sources = {(payment["party"].lower(), payment["cents"] < 0) for payment in recurring}
    active = sorted((payment for payment in recurring if payment["is_active"]), key=lambda payment: payment["cents"])

    line_actual = [None] * len(lines)
    line_due_day = [1] * len(lines)
    for payment in active:
        if payment["line"] is not None and payment["months"] == 1:
            line_actual[payment["line"]] = (line_actual[payment["line"]] or 0) + payment["cents"]
            line_due_day[payment["line"]] = payment["last_date"].day

    card_flows = load_card_flows(database)
    for cash_flow in card_flows:
        cash_flow["line"] = matching_line(cash_flow, lines) if settings["budget"] else None
    for payment in find_recurring(card_flows, today, settings["varying_bills"]):
        is_card_line = payment["line"] is not None and lines[payment["line"]].get("by_card")
        if payment["is_active"] and is_card_line and payment["months"] == 1:
            line_actual[payment["line"]] = (line_actual[payment["line"]] or 0) + payment["cents"]
            line_due_day[payment["line"]] = payment["last_date"].day

    comparison_start = month_start(today, -BUDGET_COMPARISON_MONTHS)
    line_recent_one_offs = [0] * len(lines)
    line_spent = [0] * len(lines)
    line_spent_one_offs = [0] * len(lines)
    for cash_flow in cash_flows:
        if cash_flow["line"] is None:
            continue
        is_recurring = (cash_flow["party"].lower(), cash_flow["cents"] < 0) in recurring_sources
        if not is_recurring and comparison_start <= cash_flow["date"] < month_start(today):
            line_recent_one_offs[cash_flow["line"]] += cash_flow["cents"] / BUDGET_COMPARISON_MONTHS
        if month_start(today) <= cash_flow["date"] <= today:
            line_spent[cash_flow["line"]] += cash_flow["cents"]
            if not is_recurring:
                line_spent_one_offs[cash_flow["line"]] += cash_flow["cents"]
    for cash_flow in card_flows:
        is_card_line = cash_flow["line"] is not None and lines[cash_flow["line"]].get("by_card")
        if is_card_line and month_start(today) <= cash_flow["date"] <= today:
            line_spent[cash_flow["line"]] += cash_flow["cents"]

    planned_purchases = []
    for index, purchase in enumerate(planned):
        payments = [cash_flow for cash_flow in cash_flows if cash_flow["planned"] == index]
        matched = sum(cash_flow["cents"] for cash_flow in payments)
        left = purchase["cents"] - matched
        remaining = 0 if purchase["is_paid"] or left * purchase["cents"] <= 0 else left
        last_month = date.fromisoformat((purchase["until"] or purchase["month"]) + "-01")
        if purchase["is_paid"]:
            status = "paid"
        elif not remaining:
            status = "matched"
        elif last_month < month_start(today):
            status = "not matched yet"
        else:
            status = "planned"
        planned_purchases.append({**purchase, "index": index, "matched": matched, "remaining": remaining, "status": status, "payments": payments})

    latest_balances = (
        "SELECT a.source, b.amount_cents FROM balances b JOIN accounts a ON a.id = b.account_id "
        "WHERE b.date = (SELECT MAX(date) FROM balances WHERE account_id = b.account_id)"
    )
    latest = database.execute(latest_balances).fetchall()
    investment_now = sum(cents for source, cents in latest if source == "trading212")
    bank_rows = [
        tuple(row)
        for row in database.execute(
            "SELECT t.booking_date, t.amount_cents FROM transactions t JOIN accounts a ON a.id = t.account_id WHERE a.source = 'enable_banking'"
        )
    ]
    first_bank_day = min((booking_date for booking_date, _ in bank_rows), default="")
    savings_rows = [
        tuple(row)
        for row in database.execute(
            "SELECT t.booking_date, t.amount_cents FROM transactions t JOIN accounts a ON a.id = t.account_id WHERE a.source = 'savings' AND t.booking_date >= ?",
            (first_bank_day,),
        )
    ] + [(transfer["booking_date"], transfer["cents"]) for transfer in transfers_after_import(database)]
    cards = settle_cards(database, today)
    return {
        "today": today,
        "settings": settings,
        "budget": budget,
        "lines": lines,
        "line_starts": [
            date.fromisoformat(start_month + "-01") if settings["budget"] and (start_month := line.get("from") or budget["start_month"]) else None
            for line in lines
        ],
        "cash_flows": cash_flows,
        "card_flows": card_flows,
        "recurring": recurring,
        "recurring_sources": recurring_sources,
        "one_off_season": one_off_season(cash_flows, recurring_sources, today),
        "planned": planned_purchases,
        "extra_pay": extra_pay(cash_flows, active, recurring, country_of(load_config(), database)),
        "active": active,
        "line_actual": line_actual,
        "line_forecast": [budgeted["cents"] if actual is None else actual for budgeted, actual in zip(lines, line_actual)],
        "line_due_day": line_due_day,
        "line_recent_one_offs": line_recent_one_offs,
        "line_spent": line_spent,
        "line_spent_one_offs": line_spent_one_offs,
        "balance_now": sum(cents for source, cents in latest if source == "enable_banking") + sum(savings_balances(database).values()),
        "card_unpaid": {"cents": cards["unpaid"], "due": cards["due"]},
        "investment_now": investment_now,
        "monthly_deposit": monthly_deposit,
        "deposit_now": next(
            (
                {"cents": -payment["cents"] * (52 / 12 / payment["weeks"] if payment["weeks"] else 1 / payment["months"]), "day": payment["last_date"].day}
                for payment in active
                if payment["party"] == TRADING212_DEPOSIT
            ),
            {"cents": 0, "day": 1},
        ),
        "investment_return": past_annual_return(database, investment_now, today),
        "bank_rows": bank_rows + savings_rows,
        "dividend_rows": database.execute("SELECT paid_on, amount_cents FROM trading212_dividends").fetchall(),
        "deposit_rows": database.execute(
            "SELECT booking_date, amount_cents FROM transactions WHERE account_id = 'trading212' AND description IN ('DEPOSIT', 'WITHDRAW')"
        ).fetchall(),
    }
