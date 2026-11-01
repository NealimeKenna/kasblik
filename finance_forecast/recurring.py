from datetime import timedelta

from finance_forecast.dates import add_months

RECURRING_GAPS = {1: "monthly", 3: "quarterly", 12: "yearly"}
BIWEEKLY = timedelta(days=14)
SAME_DATE_TOLERANCE = timedelta(days=3)
DATE_TOLERANCE_PER_GAP = {1: SAME_DATE_TOLERANCE, 3: SAME_DATE_TOLERANCE, 12: timedelta(days=31)}
VARYING_BILL_PAYMENTS = 3
VARYING_BILL_AVERAGE_PERIOD = timedelta(days=365)
NEVER_RECURRING_PAYMENT_TYPES = {"Betaalautomaat", "Geldautomaat"}


def next_date(day, weeks, months, count=1):
    return day + timedelta(weeks=weeks * count) if weeks else add_months(day, months * count)


def cadence_label(weeks, months):
    if weeks:
        return "weekly" if weeks == 1 else f"every {weeks} weeks"
    if months % 12 == 0:
        return "yearly" if months == 12 else f"every {months // 12} years"
    return {1: "monthly", 3: "quarterly"}.get(months, f"every {months} months")


def date_tolerance(months):
    return DATE_TOLERANCE_PER_GAP[12] if months and months >= 12 else SAME_DATE_TOLERANCE


def find_recurring(cash_flows, today, include_varying_bills):
    def matching_gap(earlier, later):
        if abs(later["date"] - earlier["date"] - BIWEEKLY) <= SAME_DATE_TOLERANCE:
            return "biweekly"
        return next((months for months in RECURRING_GAPS if abs(later["date"] - add_months(earlier["date"], months)) <= DATE_TOLERANCE_PER_GAP[months]), None)

    def recurring_payment(gap, last, cents, is_varying, is_last_payment):
        weeks, months = (2, None) if gap == "biweekly" else (None, gap)
        next_due = next_date(last["date"], weeks, months)
        tolerance = date_tolerance(months)
        period = cadence_label(weeks, months)
        return {
            "party": last["party"],
            "period": f"{period}, varies" if is_varying else period,
            "weeks": weeks,
            "months": months,
            "until": None,
            "cents": cents,
            "last_date": last["date"],
            "is_active": is_last_payment and today <= next_due + tolerance,
            "line": last["line"],
        }

    parties = {}
    for cash_flow in cash_flows:
        if cash_flow["payment_type"] not in NEVER_RECURRING_PAYMENT_TYPES:
            parties.setdefault((cash_flow["account_id"], cash_flow["party"].lower(), cash_flow["cents"] < 0), []).append(cash_flow)

    recurring = []
    for payments in parties.values():
        payments.sort(key=lambda cash_flow: cash_flow["date"])
        same_amounts = {}
        for payment in payments:
            same_amounts.setdefault(payment["cents"], []).append(payment)
        fixed_amounts = []
        for group in same_amounts.values():
            repeats = [(gap, later) for earlier, later in zip(group, group[1:]) if (gap := matching_gap(earlier, later)) is not None]
            if repeats:
                gap, last = repeats[-1]
                is_longer_gap = gap not in ("biweekly", 1)
                is_part_of_monthly_bill = any(matching_gap(other, last) == 1 or matching_gap(last, other) == 1 for other in payments)
                if not (is_longer_gap and is_part_of_monthly_bill):
                    fixed_amounts.append(recurring_payment(gap, last, last["cents"], False, last is group[-1]))
        recurring += fixed_amounts

        latest = payments[-VARYING_BILL_PAYMENTS:]
        is_monthly = len(latest) == VARYING_BILL_PAYMENTS and all(matching_gap(earlier, later) == 1 for earlier, later in zip(latest, latest[1:]))
        has_active_fixed_amount = any(payment["is_active"] for payment in fixed_amounts)
        is_varying = len({payment["cents"] for payment in latest}) > 1
        if include_varying_bills and is_monthly and is_varying and not has_active_fixed_amount:
            last_year = [payment for payment in payments if payment["date"] > latest[-1]["date"] - VARYING_BILL_AVERAGE_PERIOD]
            average = round(sum(payment["cents"] for payment in last_year) / len(last_year))
            recurring.append(recurring_payment(1, latest[-1], average, True, True))
    return recurring
