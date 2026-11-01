import calendar
from datetime import date, timedelta

from finance_forecast.cash_flows import TRADING212_DEPOSIT, is_card_bill
from finance_forecast.dates import month_start
from finance_forecast.holiday_pay import HOLIDAY_PAY_MONTH
from finance_forecast.recurring import next_date


def line_has_ended(line, month):
    return bool(line.get("until")) and month > date.fromisoformat(line["until"] + "-01")


def card_lines_cents(model, month):
    if model["budget_start"] is None or month < model["budget_start"]:
        return 0
    return sum(
        cents
        for line, cents in zip(model["lines"], model["line_forecast"])
        if line.get("by_card") and not line_has_ended(line, month)
    )


def line_payment(model, month, due, expected, spent):
    today = model["today"]
    if month != month_start(today):
        return due, expected
    left = expected - spent
    return max(due, today + timedelta(days=1)), left if left * expected > 0 else 0


def forecast_events(model, end):
    today, budget_start, settings = model["today"], model["budget_start"], model["settings"]
    events = []
    for payment in model["active"]:
        replaced_by_what_if = model["monthly_deposit"] is not None
        if payment["party"] == TRADING212_DEPOSIT and (not settings["trading212_deposits"] or replaced_by_what_if):
            continue
        label = payment["party"] if payment["line"] is None else model["lines"][payment["line"]]["name"]
        count = 1
        while True:
            due = next_date(payment["last_date"], payment["weeks"], payment["months"], count)
            if due > end or (payment["until"] and due > payment["until"]):
                break
            covered_by_budget = budget_start is not None and due >= budget_start and payment["line"] is not None
            if due > today and not covered_by_budget:
                cents = payment["cents"]
                if is_card_bill(payment["party"]):
                    cents = min(0, cents - card_lines_cents(model, month_start(due)))
                events.append({"date": due, "cents": cents, "label": label, "is_deposit": payment["party"] == TRADING212_DEPOSIT, "is_one_off": False})
            count += 1
    if settings["budget"]:
        month = month_start(today)
        while month <= end and (budget_start is None or month < budget_start):
            last_day = calendar.monthrange(month.year, month.month)[1]
            for line, expected, spent, due_day in zip(model["lines"], model["line_recent_one_offs"], model["line_spent_one_offs"], model["line_due_day"]):
                if line_has_ended(line, month):
                    continue
                due, cents = line_payment(model, month, month.replace(day=min(due_day, last_day)), expected, spent)
                if today < due <= end and due < month_start(month, 1) and round(cents):
                    events.append({"date": due, "cents": round(cents), "label": line["name"], "is_deposit": False, "is_one_off": False})
            month = month_start(month, 1)
    if budget_start is not None:
        month = max(budget_start, month_start(today))
        while month <= end:
            last_day = calendar.monthrange(month.year, month.month)[1]
            for line, expected, spent, due_day in zip(model["lines"], model["line_forecast"], model["line_spent"], model["line_due_day"]):
                if line_has_ended(line, month):
                    continue
                due, cents = line_payment(model, month, month.replace(day=min(due_day, last_day)), expected, spent)
                if today < due <= end and due < month_start(month, 1) and cents:
                    events.append({"date": due, "cents": cents, "label": line["name"], "is_deposit": False, "is_one_off": False})
            month = month_start(month, 1)
    if model["monthly_deposit"]:
        month = month_start(today)
        while month <= end:
            due = month.replace(day=min(model["deposit_now"]["day"], calendar.monthrange(month.year, month.month)[1]))
            if today < due <= end:
                events.append({"date": due, "cents": -model["monthly_deposit"], "label": TRADING212_DEPOSIT, "is_deposit": True, "is_one_off": False})
            month = month_start(month, 1)
    if model["holiday_pay"] and settings["holiday_pay"]:
        for year in range(today.year, end.year + 1):
            due = date(year, HOLIDAY_PAY_MONTH, min(model["holiday_pay"]["day"], 31))
            if today < due <= end:
                events.append({"date": due, "cents": model["holiday_pay"]["cents"], "label": "Holiday pay", "is_deposit": False, "is_one_off": False})
    season = model["one_off_season"]
    day = today + timedelta(days=1)
    while settings["one_offs"] and day <= end:
        month_cents = season["monthly"] * season["factors"][day.month - 1]
        days_in_month = calendar.monthrange(day.year, day.month)[1]
        events.append({"date": day, "cents": round(month_cents / days_in_month), "label": "One-off allowance", "is_deposit": False, "is_one_off": True})
        day += timedelta(days=1)
    return sorted(events, key=lambda event: event["date"])
