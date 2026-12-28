import bisect
import math
import statistics
from datetime import date

TRADING_DAYS_PER_YEAR = 252


def last_known(series, day):
    index = bisect.bisect_right(series, (day, float("inf"))) - 1
    return series[index][1] if index >= 0 else None


def investment_values(database, days):
    fills = database.execute("SELECT ticker, quantity, substr(filled_at, 1, 10) FROM trading212_fills ORDER BY filled_at").fetchall()
    prices = {}
    for ticker, day, close in database.execute("SELECT ticker, date, close FROM prices ORDER BY date"):
        prices.setdefault(ticker, []).append((day, close))
    rates = [(day, rate) for day, rate in database.execute("SELECT date, rate FROM usd_per_eur ORDER BY date")]
    cash_changes = database.execute(
        """
        SELECT booking_date, amount_cents FROM transactions WHERE account_id = 'trading212'
        UNION ALL SELECT paid_on, amount_cents FROM trading212_dividends
        UNION ALL SELECT substr(filled_at, 1, 10), -SIGN(quantity) * ROUND(json_extract(raw, '$.fill.walletImpact.netValue') * 100)
            FROM trading212_fills
        ORDER BY 1
        """
    ).fetchall()

    values = {}
    held = {}
    cash = 0
    next_fill = 0
    next_cash_change = 0
    for day in sorted(days):
        while next_fill < len(fills) and fills[next_fill][2] <= day:
            ticker, quantity, _ = fills[next_fill]
            held[ticker] = held.get(ticker, 0) + quantity
            next_fill += 1
        while next_cash_change < len(cash_changes) and cash_changes[next_cash_change][0] <= day:
            cash += cash_changes[next_cash_change][1]
            next_cash_change += 1
        positions = {ticker: quantity for ticker, quantity in held.items() if abs(quantity) > 1e-9}
        closes = {ticker: last_known(prices.get(ticker, []), day) for ticker in positions}
        if None in closes.values():
            values[day] = None
            continue
        stocks = sum(quantity * closes[ticker] for ticker, quantity in positions.items()) / last_known(rates, day) * 100 if positions else 0
        values[day] = round(stocks + cash)
    return values


def past_annual_return(database, value_cents, today):
    flows = [
        (date.fromisoformat(row["booking_date"]), row["amount_cents"])
        for row in database.execute(
            "SELECT booking_date, amount_cents FROM transactions WHERE account_id = 'trading212' AND description IN ('DEPOSIT', 'WITHDRAW')"
        )
    ]
    if not flows:
        return {"annual": 0, "dividend_annual": 0, "price_annual": 0, "portfolio_annual": 0, "volatility": 0, "since": None, "net_deposits": 0}
    first_date = min(day for day, _ in flows)
    period_days = (today - first_date).days
    net_deposits = sum(cents for _, cents in flows)
    time_weighted_deposits = sum(cents * (today - day).days / period_days for day, cents in flows)
    period_return = (value_cents - net_deposits) / time_weighted_deposits
    dividends = database.execute("SELECT COALESCE(SUM(amount_cents), 0) FROM trading212_dividends").fetchone()[0]
    annual = (1 + period_return) ** (365 / period_days) - 1
    dividend_annual = annual * (dividends / time_weighted_deposits) / period_return

    trading_days = [row[0] for row in database.execute("SELECT DISTINCT date FROM prices WHERE date >= ? ORDER BY date", (first_date.isoformat(),))]
    values = investment_values(database, trading_days)
    daily_returns = [
        (values[day] - sum(cents for flow_day, cents in flows if previous_day < flow_day.isoformat() <= day)) / values[previous_day] - 1
        for previous_day, day in zip(trading_days, trading_days[1:])
        if values[previous_day] is not None and values[day] is not None
    ]
    if len(daily_returns) < 2:
        portfolio_annual = annual
        volatility = None
    else:
        measured_years = (date.fromisoformat(trading_days[-1]) - date.fromisoformat(trading_days[0])).days / 365
        portfolio_annual = math.prod(1 + daily_return for daily_return in daily_returns) ** (1 / measured_years) - 1
        volatility = statistics.stdev(daily_returns) * TRADING_DAYS_PER_YEAR ** 0.5
    return {
        "annual": annual,
        "dividend_annual": dividend_annual,
        "price_annual": annual - dividend_annual,
        "portfolio_annual": portfolio_annual,
        "volatility": volatility,
        "since": first_date.isoformat(),
        "net_deposits": net_deposits,
    }
