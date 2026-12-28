import math
import statistics
from datetime import timedelta

from kasblik.cash_flows import TRADING212_DEPOSIT
from kasblik.dates import month_start
from kasblik.events import forecast_events
from kasblik.investments.returns import investment_values
from kasblik.one_offs import is_one_off_spending

LIKELY_RANGE = 0.8
LIKELY_RANGE_SPREAD = statistics.NormalDist().inv_cdf(0.5 + LIKELY_RANGE / 2)


def period_starts(start, end, granularity):
    period = {"day": start, "week": start - timedelta(days=start.weekday()), "month": month_start(start)}[granularity]
    while period <= end:
        yield period
        period = {"day": period + timedelta(days=1), "week": period + timedelta(days=7), "month": month_start(period, 1)}[granularity]


def build_timeline(database, model, start, end, granularity):
    today = model["today"]
    events = forecast_events(model, end)
    periods = list(period_starts(start, end, granularity))
    period_ends = [*periods[1:], {"day": periods[-1] + timedelta(days=1), "week": periods[-1] + timedelta(days=7), "month": month_start(periods[-1], 1)}[granularity]]
    settings = model["settings"]
    growth_per_day = (1 + model["investment_return"]["portfolio_annual"]) ** (1 / 365) if settings["trading212_growth"] else 1
    volatility = model["investment_return"]["volatility"]
    has_likely_range = settings["likely_ranges"] and volatility is not None
    spread_per_year = volatility * LIKELY_RANGE_SPREAD if has_likely_range else 0
    first_bank_day = min(booking_date for booking_date, _ in model["bank_rows"])
    past_values = investment_values(database, [min(period_end - timedelta(days=1), today).isoformat() for period_end in period_ends])

    rows = []
    for period, period_end in zip(periods, period_ends):
        is_forecast = period > today
        last_day = period_end - timedelta(days=1)
        has_forecast_days = last_day > today
        forecast_start = max(period, today + timedelta(days=1))
        forecast_flows = [event for event in events if forecast_start <= event["date"] < period_end and not event["is_deposit"]]
        forecast_in = sum(event["cents"] for event in forecast_flows if event["cents"] > 0)
        forecast_out = sum(event["cents"] for event in forecast_flows if event["cents"] < 0)
        forecast_one_off = sum(event["cents"] for event in forecast_flows if event["is_one_off"])
        forecast_planned = sum(event["cents"] for event in forecast_flows if event["is_planned"])
        forecast_dividends = 0
        if has_forecast_days:
            future_events = [event for event in events if event["date"] < period_end]
            future_deposits = [event for event in future_events if event["is_deposit"]]
            invested_parts = [(model["investment_now"], (last_day - today).days)] + [
                (-event["cents"], (last_day - event["date"]).days) for event in future_deposits
            ]
            forecast_value, forecast_low, forecast_high = (
                round(sum(cents * growth_per_day**days * math.exp(spread * spread_per_year * math.sqrt(days / 365)) for cents, days in invested_parts))
                for spread in (0, -1, 1)
            )
            forecast_days = (period_end - forecast_start).days
            dividend_growth = (1 + model["investment_return"]["dividend_annual"]) ** (forecast_days / 365) - 1 if settings["trading212_growth"] else 0
            forecast_dividends = round(forecast_value * dividend_growth)
        if is_forecast:
            money_in, money_out, one_off, planned, dividends = forecast_in, forecast_out, forecast_one_off, forecast_planned, forecast_dividends
            card_bill = model["card_unpaid"]["cents"] if model["card_unpaid"]["due"] < period_end else 0
            balance = model["balance_now"] + sum(event["cents"] for event in future_events) - card_bill
            investment_value, investment_low, investment_high = forecast_value, forecast_low, forecast_high
            if not has_likely_range:
                investment_low = investment_high = None
            invested = model["investment_return"]["net_deposits"] - sum(event["cents"] for event in future_deposits)
        else:
            in_period = [
                cash_flow for cash_flow in model["cash_flows"]
                if period <= cash_flow["date"] < period_end and cash_flow["party"] != TRADING212_DEPOSIT
            ]
            money_in = forecast_in + sum(cash_flow["cents"] for cash_flow in in_period if cash_flow["cents"] > 0)
            money_out = forecast_out + sum(cash_flow["cents"] for cash_flow in in_period if cash_flow["cents"] < 0)
            one_off = forecast_one_off + sum(cash_flow["cents"] for cash_flow in in_period if is_one_off_spending(cash_flow, model["recurring_sources"]))
            planned = forecast_planned + sum(cash_flow["cents"] for cash_flow in in_period if settings["planned"] and cash_flow["planned"] is not None)
            has_bank_data = last_day.isoformat() >= first_bank_day
            balance = model["balance_now"] - sum(cents for booking_date, cents in model["bank_rows"] if booking_date >= period_end.isoformat()) if has_bank_data else None
            investment_value = model["investment_now"] if period_end > today else past_values[last_day.isoformat()]
            investment_low = investment_high = None
            invested = sum(cents for booking_date, cents in model["deposit_rows"] if booking_date < period_end.isoformat())
            dividends = forecast_dividends + sum(cents for paid_on, cents in model["dividend_rows"] if period.isoformat() <= paid_on < period_end.isoformat())
        rows.append(
            {
                "start": period.isoformat(),
                "end": last_day.isoformat(),
                "is_forecast": is_forecast,
                "is_partly_forecast": not is_forecast and has_forecast_days,
                "money_in": money_in,
                "money_out": money_out,
                "net": money_in + money_out,
                "one_off": one_off,
                "planned": planned,
                "balance": balance,
                "investment_value": investment_value,
                "investment_low": investment_low,
                "investment_high": investment_high,
                "invested": invested,
                "total": None if investment_value is None or balance is None else balance + investment_value,
                "total_low": None if investment_low is None else balance + investment_low,
                "total_high": None if investment_high is None else balance + investment_high,
                "dividends": dividends,
                "forecast_money_in": forecast_in,
                "forecast_money_out": forecast_out,
                "forecast_dividends": forecast_dividends,
            }
        )
    return rows
