from datetime import date

import pytest

from finance_forecast.extra_pay import extra_pay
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


def year_of_salary(year, extras):
    return [salary(date(year, month, 25), round(300000 * (1 + extras.get(month, 0)))) for month in range(1, 13)]


def learned(flows, country="NL", current=310000):
    return [(extra["month"], round(extra["ratio"], 3), extra["cents"], extra["years"]) for extra in extra_pay(flows, [monthly_salary(current)], [monthly_salary(current)], country)]


def test_dutch_holiday_pay_learned_from_may():
    assert learned(year_of_salary(2025, {5: 0.6})) == [(5, 0.6, 186000, 1)]


def test_extra_months_learned_anywhere_in_the_year():
    flows = year_of_salary(2024, {6: 1, 12: 1}) + year_of_salary(2025, {6: 1, 12: 1})
    assert learned(flows, country="ES") == [(6, 1.0, 310000, 2), (12, 1.0, 310000, 2)]


def test_small_or_one_time_extras_are_not_forecast():
    flows = year_of_salary(2023, {3: 0.1}) + year_of_salary(2024, {12: 0.5}) + year_of_salary(2025, {})
    assert learned(flows, country="DE") == []


def test_dutch_minimum_until_the_history_has_a_may():
    flows = [salary(date(2026, month, 25), 300000) for month in range(1, 5)]
    assert learned(flows) == [(5, 0.96, 297600, 0)]
    assert learned(flows, country="DE") == []
    assert learned(flows, country=None) == []


def test_no_extra_pay_without_a_salary():
    assert extra_pay([], [monthly_salary(5000, party="Gym")], [monthly_salary(5000, party="Gym")], "NL") == []
