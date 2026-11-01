import statistics
from datetime import date

from finance_forecast.cash_flows import TRADING212_DEPOSIT
from finance_forecast.dates import month_start

ONE_OFF_LEVEL_MONTHS = 36


def is_one_off(cash_flow, recurring_sources):
    is_recurring = (cash_flow["party"].lower(), cash_flow["cents"] < 0) in recurring_sources
    return cash_flow["party"] != TRADING212_DEPOSIT and not is_recurring and cash_flow["line"] is None and not cash_flow["is_household"]


def is_one_off_spending(cash_flow, recurring_sources):
    return cash_flow["cents"] < 0 and is_one_off(cash_flow, recurring_sources)


def one_off_season(cash_flows, recurring_sources, today):
    one_off_months = {}
    net_months = {}
    for cash_flow in cash_flows:
        if not is_one_off(cash_flow, recurring_sources) or cash_flow["is_one_time"]:
            continue
        month = month_start(cash_flow["date"])
        net_months[month] = net_months.get(month, 0) + cash_flow["cents"]
        if cash_flow["cents"] < 0:
            one_off_months[month] = one_off_months.get(month, 0) + cash_flow["cents"]
    first_full_year = min(cash_flow["date"] for cash_flow in cash_flows).year + 1
    year_shares = []
    for year in range(first_full_year, today.year):
        months = [one_off_months.get(date(year, month, 1), 0) for month in range(1, 13)]
        if sum(months):
            year_shares.append([cents / sum(months) for cents in months])
    medians = [statistics.median(shares[index] for shares in year_shares) for index in range(12)] if year_shares else [1] * 12
    level_period = sum(net_months.get(month_start(today, -offset), 0) for offset in range(1, ONE_OFF_LEVEL_MONTHS + 1))
    return {
        "monthly": level_period / ONE_OFF_LEVEL_MONTHS,
        "level_months": ONE_OFF_LEVEL_MONTHS,
        "factors": [median * 12 / sum(medians) for median in medians],
        "years": len(year_shares),
    }
