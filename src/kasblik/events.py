import calendar
from datetime import date, timedelta

from kasblik.cash_flows import TRADING212_DEPOSIT, is_card_bill
from kasblik.dates import month_start
from kasblik.recurring import next_date


def line_has_ended(line, month):
    return bool(line.get("until")) and month > date.fromisoformat(line["until"] + "-01")


def line_has_started(model, index, month):
    start = model["line_starts"][index]
    return start is not None and month >= start


def card_lines_cents(model, month):
    return sum(
        cents
        for index, (line, cents) in enumerate(zip(model["lines"], model["line_forecast"]))
        if line.get("by_card") and line_has_started(model, index, month) and not line_has_ended(line, month)
    )


def line_payment(model, month, due, expected, spent):
    today = model["today"]
    if month != month_start(today):
        return due, expected
    left = expected - spent
    return max(due, today + timedelta(days=1)), left if left * expected > 0 else 0


def forecast_events(model, end):
    today, settings = model["today"], model["settings"]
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
            covered_by_budget = payment["line"] is not None and line_has_started(model, payment["line"], due)
            if due > today and not covered_by_budget:
                cents = payment["cents"]
                if is_card_bill(payment["party"]):
                    cents = min(0, cents - card_lines_cents(model, month_start(due)))
                events.append({"date": due, "cents": cents, "label": label, "is_deposit": payment["party"] == TRADING212_DEPOSIT, "is_one_off": False, "is_planned": False})
            count += 1
    if settings["budget"]:
        month = month_start(today)
        while month <= end:
            last_day = calendar.monthrange(month.year, month.month)[1]
            for index, line in enumerate(model["lines"]):
                if line_has_ended(line, month):
                    continue
                if line_has_started(model, index, month):
                    expected, spent = model["line_forecast"][index], model["line_spent"][index]
                else:
                    expected, spent = model["line_recent_one_offs"][index], model["line_spent_one_offs"][index]
                due, cents = line_payment(model, month, month.replace(day=min(model["line_due_day"][index], last_day)), expected, spent)
                if today < due <= end and due < month_start(month, 1) and round(cents):
                    events.append({"date": due, "cents": round(cents), "label": line["name"], "is_deposit": False, "is_one_off": False, "is_planned": False})
            month = month_start(month, 1)
    if model["monthly_deposit"]:
        month = month_start(today)
        while month <= end:
            due = month.replace(day=min(model["deposit_now"]["day"], calendar.monthrange(month.year, month.month)[1]))
            if today < due <= end:
                events.append({"date": due, "cents": -model["monthly_deposit"], "label": TRADING212_DEPOSIT, "is_deposit": True, "is_one_off": False, "is_planned": False})
            month = month_start(month, 1)
    for extra in model["extra_pay"] if settings["extra_pay"] else []:
        for year in range(today.year, end.year + 1):
            due = date(year, extra["month"], min(extra["day"], calendar.monthrange(year, extra["month"])[1]))
            if today < due <= end:
                events.append({"date": due, "cents": extra["cents"], "label": f"Extra pay, {due:%B}", "is_deposit": False, "is_one_off": False, "is_planned": False})
    for purchase in model["planned"] if settings["planned"] else []:
        if not purchase["remaining"]:
            continue
        first_month = max(date.fromisoformat(purchase["month"] + "-01"), month_start(today))
        last_month = max(date.fromisoformat((purchase["until"] or purchase["month"]) + "-01"), month_start(today))
        months = []
        month = first_month
        while month <= last_month:
            months.append(month)
            month = month_start(month, 1)
        for position, month in enumerate(months):
            due = max(month, today + timedelta(days=1))
            share = round(purchase["remaining"] * (position + 1) / len(months)) - round(purchase["remaining"] * position / len(months))
            if due <= end:
                events.append({"date": due, "cents": share, "label": purchase["name"], "is_deposit": False, "is_one_off": True, "is_planned": True})
    season = model["one_off_season"]
    day = today + timedelta(days=1)
    while settings["one_offs"] and day <= end:
        month_cents = season["monthly"] * season["factors"][day.month - 1]
        days_in_month = calendar.monthrange(day.year, day.month)[1]
        events.append({"date": day, "cents": round(month_cents / days_in_month), "label": "One-off allowance", "is_deposit": False, "is_one_off": True, "is_planned": False})
        day += timedelta(days=1)
    return sorted(events, key=lambda event: event["date"])
