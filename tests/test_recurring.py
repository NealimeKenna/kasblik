from datetime import date

from finance_forecast.dates import add_months, month_start
from finance_forecast.recurring import cadence_label, find_recurring


def payment(day, cents=-1000, party="Demo Insurance", payment_type="Incasso", account_id="main"):
    return {"account_id": account_id, "date": day, "cents": cents, "party": party, "payment_type": payment_type, "line": None}


def test_add_months_clamps_to_month_end():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)
    assert add_months(date(2026, 3, 31), -13) == date(2025, 2, 28)


def test_month_start_crosses_years():
    assert month_start(date(2026, 1, 15), -1) == date(2025, 12, 1)
    assert month_start(date(2026, 12, 15), 1) == date(2027, 1, 1)


def test_cadence_labels():
    assert [cadence_label(2, None), cadence_label(None, 1), cadence_label(None, 3), cadence_label(None, 24)] == [
        "every 2 weeks",
        "monthly",
        "quarterly",
        "every 2 years",
    ]


def test_monthly_payment_within_three_days_is_recurring():
    payments = [payment(date(2026, 1, 1)), payment(date(2026, 2, 3)), payment(date(2026, 3, 1))]
    [recurring] = find_recurring(payments, date(2026, 3, 15), True)
    assert (recurring["months"], recurring["period"], recurring["cents"], recurring["is_active"]) == (1, "monthly", -1000, True)


def test_payment_four_days_off_is_not_recurring():
    assert find_recurring([payment(date(2026, 1, 1)), payment(date(2026, 2, 5))], date(2026, 2, 10), True) == []


def test_recurring_payment_stops_when_next_one_is_late():
    payments = [payment(date(2026, 1, 1)), payment(date(2026, 2, 1))]
    [recurring] = find_recurring(payments, date(2026, 3, 5), True)
    assert recurring["is_active"] is False


def test_biweekly_and_yearly_payments():
    biweekly = [payment(date(2026, 1, 1), party="Cleaner"), payment(date(2026, 1, 15), party="Cleaner")]
    yearly = [payment(date(2025, 3, 10), party="Municipality"), payment(date(2026, 3, 28), party="Municipality")]
    found = {item["party"]: item for item in find_recurring(biweekly + yearly, date(2026, 1, 20), True)}
    assert (found["Cleaner"]["weeks"], found["Cleaner"]["period"]) == (2, "every 2 weeks")
    assert (found["Municipality"]["months"], found["Municipality"]["period"]) == (12, "yearly")


def test_card_terminal_and_atm_payments_never_recur():
    payments = [payment(date(2026, month, 1), payment_type=payment_type) for month in (1, 2, 3) for payment_type in ("Betaalautomaat", "Geldautomaat")]
    assert find_recurring(payments, date(2026, 3, 10), True) == []


def test_same_party_on_other_account_is_separate():
    payments = [payment(date(2026, 1, 1), account_id="main"), payment(date(2026, 2, 1), account_id="joint")]
    assert find_recurring(payments, date(2026, 2, 10), True) == []


def test_varying_bill_with_an_amount_repeated_a_year_later_stays_monthly():
    amounts = [-9000, -11000, -13000, -10000, -12000, -14000, -9500, -10500, -11500, -12500, -13500, -14500]
    payments = [payment(date(2025, month, 3), cents) for month, cents in zip(range(1, 13), amounts)]
    payments += [payment(date(2026, 1, 3), -9000), payment(date(2026, 2, 3), -10000)]
    [recurring] = find_recurring(payments, date(2026, 2, 10), True)
    assert (recurring["period"], recurring["is_active"]) == ("monthly, varies", True)
    assert find_recurring(payments, date(2026, 2, 10), False) == []


def test_varying_monthly_bill_uses_last_year_average():
    payments = [payment(date(2026, month, 3), cents) for month, cents in ((1, -9000), (2, -11000), (3, -13000))]
    [recurring] = find_recurring(payments, date(2026, 3, 10), True)
    assert (recurring["period"], recurring["cents"], recurring["is_active"]) == ("monthly, varies", -11000, True)
    assert find_recurring(payments, date(2026, 3, 10), False) == []
