from datetime import date, timedelta

from kasblik.cash_flows import TRADING212_DEPOSIT
from kasblik.dates import month_start
from kasblik.events import forecast_events
from kasblik.model import BUDGET_COMPARISON_MONTHS, build_model, matching_line
from kasblik.one_offs import ONE_OFF_LEVEL_MONTHS, is_one_off, is_one_off_spending
from kasblik.timeline import build_timeline

HISTORY_MONTHS = 12
GAIN_MONTHS = 12
NEW_PAYMENT_PERIOD = timedelta(days=45)
NEW_PAYMENTS_SHOWN = 15
NEW_PAYMENT_MINIMUM = 100
LINE_DETAIL_MONTHS = 12
LINE_TRANSACTION_MONTHS = 24
WHAT_IF_YEARS = (1, 5, 10)
LARGE_ONE_OFF = 100000
ONE_OFFS_SHOWN = 10


def build_forecast(database, months):
    today = date.today()
    model = build_model(database, today)
    lines = model["lines"]
    first_history_month = month_start(today, -HISTORY_MONTHS)
    first_comparison_month = month_start(today, -BUDGET_COMPARISON_MONTHS)
    this_month = month_start(today)
    history = {month_start(first_history_month, offset): {"income": 0, "spending": 0, "one_off_spending": 0} for offset in range(HISTORY_MONTHS)}
    line_recent = [0] * len(lines)
    line_this_month = [0] * len(lines)
    recent_one_offs = {}
    for cash_flow in model["card_flows"]:
        month = month_start(cash_flow["date"])
        if cash_flow["line"] is not None and month == this_month:
            line_this_month[cash_flow["line"]] += cash_flow["cents"]
        elif cash_flow["line"] is not None and month >= first_comparison_month:
            line_recent[cash_flow["line"]] += cash_flow["cents"]
    for cash_flow in model["cash_flows"]:
        month = month_start(cash_flow["date"])
        if cash_flow["line"] is not None:
            if month == this_month:
                line_this_month[cash_flow["line"]] += cash_flow["cents"]
            elif month >= first_comparison_month:
                line_recent[cash_flow["line"]] += cash_flow["cents"]
        if not first_history_month <= month < this_month or cash_flow["party"] == TRADING212_DEPOSIT:
            continue
        is_spending = cash_flow["cents"] < 0
        history[month]["spending" if is_spending else "income"] += cash_flow["cents"]
        if is_one_off_spending(cash_flow, model["recurring_sources"]):
            history[month]["one_off_spending"] += cash_flow["cents"]
            if month >= first_comparison_month:
                recent_one_offs[cash_flow["party"]] = recent_one_offs.get(cash_flow["party"], 0) + cash_flow["cents"]

    projection = build_timeline(database, model, month_start(today, 1), month_start(today, months + 1) - timedelta(days=1), "month")
    year_parts = {}
    for event in forecast_events(model, month_start(today, GAIN_MONTHS + 1) - timedelta(days=1)):
        if event["date"] >= month_start(today, 1) and not event["is_deposit"] and not event["is_one_off"]:
            year_parts[event["label"]] = year_parts.get(event["label"], 0) + event["cents"] / GAIN_MONTHS
    coming = build_timeline(database, model, month_start(today, 1), month_start(today, GAIN_MONTHS + 1) - timedelta(days=1), "month")
    past = build_timeline(database, model, month_start(today, -GAIN_MONTHS - 1), this_month - timedelta(days=1), "month")
    coming_deposits = coming[-1]["invested"] - model["investment_return"]["net_deposits"]
    past_deposits = past[-1]["invested"] - past[0]["invested"]
    has_past_values = past[0]["investment_value"] is not None and past[-1]["investment_value"] is not None
    average_gain = {
        "months": GAIN_MONTHS,
        "income": sum(row["money_in"] for row in coming) / GAIN_MONTHS,
        "fixed": sum(row["money_out"] - row["one_off"] for row in coming) / GAIN_MONTHS,
        "one_off": sum(row["one_off"] for row in coming) / GAIN_MONTHS,
        "planned": sum(row["planned"] for row in coming) / GAIN_MONTHS,
        "kept": sum(row["net"] for row in coming) / GAIN_MONTHS,
        "investment_growth": (coming[-1]["investment_value"] - model["investment_now"] - coming_deposits) / GAIN_MONTHS,
        "investment_deposits": coming_deposits / GAIN_MONTHS,
        "investment_dividends": sum(row["dividends"] for row in coming) / GAIN_MONTHS,
        "investment_end": {key: coming[-1][key] for key in ("start", "investment_value", "investment_low", "investment_high")},
        "one_off_months": [{"month": row["start"][:7], "cents": row["one_off"]} for row in coming],
        "past_one_off": sum(
            cash_flow["cents"] for cash_flow in model["cash_flows"]
            if month_start(today, -GAIN_MONTHS) <= cash_flow["date"] < this_month and is_one_off(cash_flow, model["recurring_sources"])
        ) / GAIN_MONTHS,
        "past_kept": sum(row["net"] for row in past[1:]) / GAIN_MONTHS,
        "past_investment_growth": (
            (past[-1]["investment_value"] - past[0]["investment_value"] - past_deposits) / GAIN_MONTHS if has_past_values else None
        ),
    }
    payment_keys_seen = set()
    detected = [payment for payment in model["active"] if not payment["period"].endswith(", marked")]
    varying_parties = {payment["party"].lower() for payment in detected if payment["period"].endswith("varies")}
    fixed_payments = {(payment["party"].lower(), payment["cents"]) for payment in detected}
    new_payments = []
    for cash_flow in sorted(model["cash_flows"], key=lambda cash_flow: cash_flow["date"]):
        key = (cash_flow["account_id"], cash_flow["party"].lower(), cash_flow["cents"])
        is_first = key not in payment_keys_seen
        payment_keys_seen.add(key)
        is_candidate = (
            cash_flow["can_recur"]
            and not cash_flow["is_household"]
            and cash_flow["line"] is None
            and cash_flow["party"].lower() not in varying_parties
            and (cash_flow["party"].lower(), cash_flow["cents"]) not in fixed_payments
            and abs(cash_flow["cents"]) >= NEW_PAYMENT_MINIMUM
        )
        if is_first and is_candidate and cash_flow["date"] >= today - NEW_PAYMENT_PERIOD:
            new_payments.append(
                {
                    "id": cash_flow["id"],
                    "date": cash_flow["date"].isoformat(),
                    "party": cash_flow["party"],
                    "cents": cash_flow["cents"],
                    "repeat": cash_flow["repeat"],
                }
            )
    dividends_by_stock = database.execute(
        "SELECT ticker, SUM(amount_cents) FROM trading212_dividends WHERE paid_on > ? GROUP BY ticker ORDER BY 2 DESC",
        ((today - timedelta(days=365)).isoformat(),),
    ).fetchall()
    return {
        "today": today.isoformat(),
        "first_date": min(cash_flow["date"] for cash_flow in model["cash_flows"]).isoformat(),
        "balance": model["balance_now"],
        "has_investments": model["investment_return"]["since"] is not None,
        "investments": {
            "value": model["investment_now"],
            "dividends_last_year": sum(cents for paid_on, cents in model["dividend_rows"] if paid_on > (today - timedelta(days=365)).isoformat()),
            **model["investment_return"],
        },
        "recurring": [
            {
                "party": payment["party"],
                "period": payment["period"],
                "cents": payment["cents"],
                "last_date": payment["last_date"].isoformat(),
                "until": payment["until"].isoformat() if payment["until"] else None,
            }
            for payment in model["active"]
        ],
        "one_off_spending_average": sum(totals["one_off_spending"] for totals in history.values()) // HISTORY_MONTHS,
        "one_off_season": model["one_off_season"],
        "extra_pay": model["extra_pay"],
        "large_one_off_minimum": LARGE_ONE_OFF,
        "average_gain": average_gain,
        "deposit_now": round(model["deposit_now"]["cents"]),
        "new_payments": sorted(new_payments, key=lambda payment: payment["date"], reverse=True)[:NEW_PAYMENTS_SHOWN],
        "average_parts": [{"label": label, "cents": cents} for label, cents in sorted(year_parts.items(), key=lambda item: -abs(item[1])) if round(cents)],
        "dividends_by_stock": [{"stock": ticker.split("_")[0], "cents": cents} for ticker, cents in dividends_by_stock],
        "large_one_offs": [
            {
                "id": cash_flow["id"],
                "date": cash_flow["date"].isoformat(),
                "party": cash_flow["party"],
                "description": cash_flow["description"],
                "cents": cash_flow["cents"],
                "is_one_time": cash_flow["is_one_time"],
                "planned": model["planned"][cash_flow["planned"]]["name"] if model["settings"]["planned"] and cash_flow["planned"] is not None else None,
            }
            for cash_flow in sorted(model["cash_flows"], key=lambda cash_flow: cash_flow["date"], reverse=True)
            if cash_flow["cents"] <= -LARGE_ONE_OFF
            and cash_flow["date"] >= month_start(today, -ONE_OFF_LEVEL_MONTHS)
            and is_one_off_spending(cash_flow, model["recurring_sources"])
        ],
        "planned": [
            {
                **{key: purchase[key] for key in ("index", "name", "cents", "month", "until", "match", "added", "is_paid", "matched", "remaining", "status")},
                "payments": [
                    {"date": cash_flow["date"].isoformat(), "party": cash_flow["party"], "description": cash_flow["description"], "cents": cash_flow["cents"]}
                    for cash_flow in sorted(purchase["payments"], key=lambda cash_flow: cash_flow["date"])
                ],
            }
            for purchase in model["planned"]
        ],
        "settings": model["settings"],
        "recent_one_offs": [
            {"party": party, "average": cents // BUDGET_COMPARISON_MONTHS}
            for party, cents in sorted(recent_one_offs.items(), key=lambda item: item[1])[:ONE_OFFS_SHOWN]
        ],
        "budget": {
            "start_month": model["budget"]["start_month"],
            "comparison_months": BUDGET_COMPARISON_MONTHS,
            "lines": [
                {
                    **line,
                    "index": index,
                    "recent_average": line_recent[index] // BUDGET_COMPARISON_MONTHS,
                    "this_month": line_this_month[index],
                    "actual_recurring": model["line_actual"][index],
                    "forecast": model["line_forecast"][index],
                }
                for index, line in enumerate(lines)
            ],
        },
        "history": [{"month": f"{month:%Y-%m}", **totals} for month, totals in history.items()],
        "projection": [{**row, "month": row["start"][:7]} for row in projection],
    }


def what_if(database, monthly_deposit):
    today = date.today()
    model = build_model(database, today, monthly_deposit)
    rows = build_timeline(database, model, month_start(today, 1), month_start(today, 12 * max(WHAT_IF_YEARS) + 1) - timedelta(days=1), "month")
    lowest = min(rows, key=lambda row: row["balance"])
    return {
        "monthly_deposit": monthly_deposit,
        "deposit_now": round(model["deposit_now"]["cents"]),
        "lowest_balance": {"month": lowest["start"][:7], "cents": lowest["balance"]},
        "horizons": [
            {
                "years": years,
                "month": rows[12 * years - 1]["start"][:7],
                **{key: rows[12 * years - 1][key] for key in ("balance", "investment_value", "investment_low", "investment_high", "total")},
                "invested": rows[12 * years - 1]["invested"],
            }
            for years in WHAT_IF_YEARS
        ],
    }


def budget_line_details(database, index):
    today = date.today()
    model = build_model(database, today)
    lines = model["lines"]
    if not 0 <= index < len(lines):
        raise ValueError(f"no budget line {index}")
    accounts = {
        row["id"]: {"bank": row["bank"], "name": row["name"], "source": row["source"]} for row in database.execute("SELECT id, bank, name, source FROM accounts")
    }
    matched = sorted(
        (cash_flow for cash_flow in model["cash_flows"] + model["card_flows"] if matching_line(cash_flow, lines) == index),
        key=lambda cash_flow: cash_flow["date"],
        reverse=True,
    )
    this_month = month_start(today)
    months = [month_start(today, -offset) for offset in range(LINE_DETAIL_MONTHS, 0, -1)]
    per_month = {month: 0 for month in months}
    for cash_flow in matched:
        month = month_start(cash_flow["date"])
        if month in per_month:
            per_month[month] += cash_flow["cents"]
    shown_from = month_start(today, -LINE_TRANSACTION_MONTHS)
    return {
        "line": {**lines[index], "index": index},
        "forecast": model["line_forecast"][index],
        "is_actual": model["line_actual"][index] is not None,
        "this_month": sum(cash_flow["cents"] for cash_flow in matched if cash_flow["date"] >= this_month),
        "average_3_months": sum(per_month[month] for month in months[-3:]) / 3,
        "average_12_months": sum(per_month.values()) / LINE_DETAIL_MONTHS,
        "months": [{"month": f"{month:%Y-%m}", "cents": cents} for month, cents in per_month.items()],
        "transaction_count": len(matched),
        "transactions_from": shown_from.isoformat(),
        "transactions": [
            {
                "date": cash_flow["date"].isoformat(),
                "party": cash_flow["party"],
                "description": cash_flow["description"],
                "account": accounts[cash_flow["account_id"]],
                "cents": cash_flow["cents"],
                "is_recurring": (cash_flow["party"].lower(), cash_flow["cents"] < 0) in model["recurring_sources"],
            }
            for cash_flow in matched
            if cash_flow["date"] >= shown_from
        ],
    }
