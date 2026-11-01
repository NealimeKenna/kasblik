from datetime import date

import pytest

from finance_forecast.holiday_pay import DEFAULT_HOLIDAY_PAY_RATE, holiday_pay
from finance_forecast.one_offs import one_off_season


def flow(day, cents, party="Shop", is_household=False, is_one_time=False, line=None):
    return {"date": day, "cents": cents, "party": party, "line": line, "is_household": is_household, "is_one_time": is_one_time}


def test_one_off_level_is_net_of_money_back_and_skips_excluded_payments():
    today = date(2026, 6, 15)
    flows = [
        flow(date(2023, 1, 5), -100),
        flow(date(2025, 2, 10), -36000),
        flow(date(2025, 3, 10), 3600, party="Refund"),
        flow(date(2025, 4, 10), -50000, is_one_time=True),
        flow(date(2025, 4, 11), -50000, is_household=True),
        flow(date(2025, 4, 12), -50000, line=0),
        flow(date(2025, 4, 13), -50000, party="Rent"),
    ]
    season = one_off_season(flows, {("rent", True)}, today)
    assert season["monthly"] == pytest.approx(-900)


def test_one_off_season_follows_past_years():
    flows = [flow(date(year, 12, 10), -10000) for year in (2023, 2024, 2025)] + [flow(date(2022, 1, 1), -1)]
    season = one_off_season(flows, set(), date(2026, 6, 15))
    assert season["years"] == 3
    assert season["factors"][11] == pytest.approx(12)
    assert sum(season["factors"]) == pytest.approx(12)


def salary(day, cents, party="Acme B.V."):
    return {"date": day, "cents": cents, "party": party}


def monthly_salary(cents, party="Acme B.V."):
    return {"party": party, "months": 1, "cents": cents, "last_date": date(2026, 4, 25)}


def test_holiday_pay_learned_from_past_may_extra():
    flows = [salary(date(2025, month, 25), 480000 if month == 5 else 300000) for month in range(1, 13)]
    learned = holiday_pay(flows, [monthly_salary(310000)], [monthly_salary(310000)])
    assert (learned["ratio"], learned["cents"], learned["years"], learned["day"]) == (pytest.approx(0.6), 186000, 1, 25)


def test_holiday_pay_falls_back_to_default_rate_without_a_may():
    flows = [salary(date(2026, month, 25), 300000) for month in range(1, 5)]
    learned = holiday_pay(flows, [monthly_salary(300000)], [monthly_salary(300000)])
    assert learned["ratio"] == pytest.approx(DEFAULT_HOLIDAY_PAY_RATE * 12)


def test_no_holiday_pay_without_a_salary():
    assert holiday_pay([], [monthly_salary(5000, party="Gym")], [monthly_salary(5000, party="Gym")]) is None
