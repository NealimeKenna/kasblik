import statistics

SALARY_MINIMUM = 100000
HOLIDAY_PAY_MONTH = 5
DEFAULT_HOLIDAY_PAY_RATE = 0.08
SALARY_PAYMENTS_FOR_A_YEAR = 6


def holiday_pay(cash_flows, active, recurring):
    employers = {payment["party"].lower() for payment in recurring if payment["months"] == 1 and payment["cents"] >= SALARY_MINIMUM}
    salaries = [payment for payment in active if payment["months"] == 1 and payment["party"].lower() in employers]
    if not salaries:
        return None
    salary = max(salaries, key=lambda payment: payment["cents"])
    employer_years = {}
    for cash_flow in cash_flows:
        if cash_flow["cents"] > 0 and cash_flow["party"].lower() in employers:
            employer_years.setdefault((cash_flow["party"].lower(), cash_flow["date"].year), []).append(cash_flow)
    extras = []
    for payments in employer_years.values():
        may = [payment["cents"] for payment in payments if payment["date"].month == HOLIDAY_PAY_MONTH]
        if len(payments) >= SALARY_PAYMENTS_FOR_A_YEAR and may:
            usual = statistics.median(payment["cents"] for payment in payments)
            extras.append((sum(may) - usual) / usual)
    ratio = statistics.median(extras) if extras else DEFAULT_HOLIDAY_PAY_RATE * 12
    return {"cents": round(salary["cents"] * ratio), "ratio": ratio, "years": len(extras), "day": salary["last_date"].day}
