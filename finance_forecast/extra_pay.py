import statistics

SALARY_MINIMUM = 100000
SALARY_PAYMENTS_FOR_A_YEAR = 6
EXTRA_PAY_MINIMUM = 0.2
FALLBACK_EXTRA_PAY = {"NL": {5: 0.08 * 12}}


def extra_pay(cash_flows, active, recurring, country):
    employers = {payment["party"].lower() for payment in recurring if payment["months"] == 1 and payment["cents"] >= SALARY_MINIMUM}
    salaries = [payment for payment in active if payment["months"] == 1 and payment["party"].lower() in employers]
    if not salaries:
        return []
    salary = max(salaries, key=lambda payment: payment["cents"])
    employer_years = {}
    for cash_flow in cash_flows:
        if cash_flow["cents"] > 0 and cash_flow["party"].lower() in employers:
            employer_years.setdefault((cash_flow["party"].lower(), cash_flow["date"].year), []).append(cash_flow)
    month_extras = {}
    for payments in employer_years.values():
        if len(payments) < SALARY_PAYMENTS_FOR_A_YEAR:
            continue
        usual = statistics.median(payment["cents"] for payment in payments)
        month_totals = {}
        for payment in payments:
            month_totals[payment["date"].month] = month_totals.get(payment["date"].month, 0) + payment["cents"]
        for month, cents in month_totals.items():
            month_extras.setdefault(month, []).append((cents - usual) / usual)
    learned = {month: statistics.median(extras) for month, extras in month_extras.items()}
    fallback = {month: ratio for month, ratio in FALLBACK_EXTRA_PAY.get(country, {}).items() if month not in learned}
    ratios = {month: ratio for month, ratio in learned.items() if ratio >= EXTRA_PAY_MINIMUM} | fallback
    return [
        {"month": month, "cents": round(salary["cents"] * ratio), "ratio": ratio, "years": len(month_extras.get(month, [])), "day": salary["last_date"].day}
        for month, ratio in sorted(ratios.items())
    ]
