from datetime import date, timedelta

import pytest

from kasblik.cash_flows import TRADING212_DEPOSIT
from kasblik.config import load_budget
from kasblik.dates import month_start
from kasblik.events import forecast_events
from kasblik.forecast import WHAT_IF_YEARS, budget_line_details, build_forecast, what_if
from kasblik.model import build_model
from kasblik.timeline import build_timeline


@pytest.fixture(scope="module")
def model(demo):
    return build_model(demo, date.today())


def active_payments(model):
    return {payment["party"]: payment for payment in model["active"]}


def test_demo_recurring_payments_are_found(model):
    active = active_payments(model)
    expected = {
        "Woonstichting Demo": ("monthly", -115000),
        "Netflix": ("monthly", -1399),
        "Spotify": ("monthly", -1099),
        "Demo Verzekering": ("monthly", -4500),
        "Gemeente Demostad": ("yearly", -35000),
        TRADING212_DEPOSIT: ("monthly", -15000),
    }
    assert {party: (active[party]["period"], active[party]["cents"]) for party in expected} == expected
    energy = [payment for payment in model["recurring"] if payment["party"] == "Demo Energie" and payment["is_active"]]
    assert [payment["period"] for payment in energy] == ["monthly, varies"]


def test_demo_groceries_and_own_transfers_are_not_recurring(model):
    parties = {payment["party"] for payment in model["recurring"]}
    assert not parties & {"Jumbo Demostad", "Albert Heijn 1234"}
    cash_flow_parties = {cash_flow["party"] for cash_flow in model["cash_flows"]}
    assert not cash_flow_parties & {"J. Doe", "A. Doe,J. Doe", "Trading 212"}


def test_demo_partner_contribution_counts_as_household(model):
    partner = [cash_flow for cash_flow in model["cash_flows"] if cash_flow["party"] == "A. Doe"]
    assert partner and all(cash_flow["is_household"] for cash_flow in partner)


def test_demo_holiday_pay_learned_from_may(model):
    [may] = model["extra_pay"]
    assert (may["month"], may["ratio"]) == (5, pytest.approx(0.6, abs=0.001))


def test_demo_one_off_season_spreads_a_year(model):
    assert sum(model["one_off_season"]["factors"]) == pytest.approx(12)


def test_balance_today_matches_bank(demo, model):
    today = model["today"]
    [row] = build_timeline(demo, model, today, today, "day")
    assert row["balance"] == model["balance_now"]


@pytest.mark.parametrize("months_ahead", [-3, -1, 0, 1, 4])
def test_days_add_up_to_their_month(demo, model, months_ahead):
    month = month_start(model["today"], months_ahead)
    month_end = month_start(month, 1) - timedelta(days=1)
    [whole] = build_timeline(demo, model, month, month_end, "month")
    days = build_timeline(demo, model, month, month_end, "day")
    for key in ("money_in", "money_out", "one_off", "dividends"):
        assert sum(day[key] for day in days) == pytest.approx(whole[key], abs=len(days)), key
    assert whole["is_partly_forecast"] == (months_ahead == 0 and month_end > model["today"])
    if not whole["is_partly_forecast"]:
        assert days[-1]["balance"] == whole["balance"]
    assert sum(day["forecast_money_out"] for day in days) == whole["forecast_money_out"]
    assert all(row["net"] == row["money_in"] + row["money_out"] for row in days)


def test_bigger_monthly_deposit_moves_money_from_bank_to_investments(demo):
    small, large = what_if(demo, 0), what_if(demo, 50000)
    for small_horizon, large_horizon in zip(small["horizons"], large["horizons"]):
        assert large_horizon["balance"] < small_horizon["balance"]
        assert large_horizon["investment_value"] > small_horizon["investment_value"]
        extra_deposits = (large_horizon["invested"] - small_horizon["invested"]) / 50000
        assert extra_deposits in (12 * small_horizon["years"], 12 * small_horizon["years"] + 1)
    assert [horizon["years"] for horizon in small["horizons"]] == list(WHAT_IF_YEARS)


def test_forecast_has_requested_months(demo):
    forecast = build_forecast(demo, 6)
    assert len(forecast["projection"]) == 6
    assert forecast["projection"][0]["month"] == f"{month_start(date.today(), 1):%Y-%m}"
    assert len(forecast["budget"]["lines"]) == 10


def test_budget_line_details_finds_its_payments(demo):
    rent = budget_line_details(demo, 2)
    assert rent["line"]["name"] == "Rent"
    assert rent["transactions"] and all(transaction["party"] == "Woonstichting Demo" for transaction in rent["transactions"])
    with pytest.raises(ValueError):
        budget_line_details(demo, 99)


def test_current_month_forecasts_what_is_left_of_each_budget_line(demo):
    today = month_start(date.today(), -2) + timedelta(days=14)
    model = build_model(demo, today)
    next_month = month_start(today, 1)
    events = [event for event in forecast_events(model, month_start(today, 2) - timedelta(days=1)) if event["label"] in ("Groceries", "Rent")]
    spent = sum(cash_flow["cents"] for cash_flow in model["cash_flows"] if cash_flow["line"] == 3 and month_start(today) <= cash_flow["date"] <= today)
    assert spent < 0
    assert [(event["label"], event["date"], event["cents"]) for event in events] == [
        ("Groceries", today + timedelta(days=1), -45000 - spent),
        ("Rent", next_month, -115000),
        ("Groceries", next_month, -45000),
    ]


def test_budget_lines_with_their_own_start_month(demo, monkeypatch):
    today = date.today()
    start = month_start(today, 3)
    budget = load_budget()
    budget["lines"].append({"name": "Childcare", "cents": -60000, "match": ["kinderopvang"], "from": f"{start:%Y-%m}", "until": None, "by_card": False})
    next(line for line in budget["lines"] if line["name"] == "Rent")["from"] = f"{start:%Y-%m}"
    monkeypatch.setattr("kasblik.model.load_budget", lambda: budget)
    end = month_start(today, 7) - timedelta(days=1)
    events = forecast_events(build_model(demo, today), end)
    childcare = [(event["date"], event["cents"]) for event in events if event["label"] == "Childcare"]
    assert [day for day, _ in childcare] == [month_start(today, offset) for offset in range(3, 7)]
    assert {cents for _, cents in childcare} == {-60000}
    rent_months = [month_start(event["date"]) for event in events if event["label"] == "Rent"]
    assert rent_months == [month_start(today, offset) for offset in range(1, 7)]
