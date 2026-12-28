import json
from datetime import date, timedelta

from kasblik.beneficiaries import NAMELESS_PARTIES, beneficiary_finder, list_categories, normalized_name, read_beneficiaries
from kasblik.cash_flows import CARD_POSTING_DELAY, TRADING212_DEPOSIT, is_card_bill, load_card_flows, load_cash_flows
from kasblik.dates import add_months, month_start
from kasblik.model import household_keys, name_key
from kasblik.queries import accounts_overview
from kasblik.recurring import find_recurring

MEASURED_MONTHS = 12
WEEKS_PER_MONTH = 52 / 12
ENDED_SERIES_MINIMUM_PAYMENTS = 3
EXPENSE_KINDS = ("all", "recurring", "incidental")
RECENT_PRICE = timedelta(days=7)
NAMELESS_LABEL = "No name"
NET_WORTH_GROUPS = {"Cash": ("enable_banking", "savings"), "Investments": ("trading212",)}


def is_bill(payment):
    return payment["cents"] < 0 and is_card_bill(f"{payment['party']} {payment['description']}")


def load_payments(database):
    household = household_keys(database) - {""}
    purchases = load_card_flows(database)
    unbilled = {}
    for purchase in purchases:
        statement = month_start(purchase["date"] + CARD_POSTING_DELAY)
        unbilled[statement] = unbilled.get(statement, 0) + purchase["cents"]
    payments = []
    for payment in sorted(load_cash_flows(database), key=lambda payment: payment["date"]):
        is_to_household = payment["cents"] < 0 and name_key(payment["party"]) in household
        if payment["party"] == TRADING212_DEPOSIT or is_to_household:
            continue
        if is_bill(payment):
            statement = month_start(payment["date"], -1)
            explained = max(payment["cents"], min(0, unbilled.get(statement, 0)))
            unbilled[statement] = unbilled.get(statement, 0) - explained
            payment["cents"] -= explained
        payments.append(payment)
    return [payment for payment in [*payments, *purchases] if payment["cents"]]


def measured_months(database, today):
    first_day = database.execute(
        "SELECT MIN(t.booking_date) FROM transactions t JOIN accounts a ON a.id = t.account_id WHERE a.source = 'enable_banking'"
    ).fetchone()[0]
    if first_day is None:
        return 1
    first_day = date.fromisoformat(first_day)
    first_full_month = first_day if first_day.day == 1 else month_start(first_day, 1)
    full_months = (today.year - first_full_month.year) * 12 + today.month - first_full_month.month
    return min(MEASURED_MONTHS, max(1, full_months))


def group_by_payee(payments, find, beneficiaries):
    payees = {}
    for payment in payments:
        name = normalized_name(payment["party"])
        beneficiary = beneficiaries.get(find(payment["party"], payment["counterparty_account"], payment["description"]))
        if beneficiary:
            payee_id, label, categories = f"beneficiary:{beneficiary['id']}", beneficiary["name"], beneficiary["categories"]
        elif name in NAMELESS_PARTIES:
            payee_id, label, categories = "nameless:out" if payment["cents"] < 0 else "nameless:in", NAMELESS_LABEL, []
        else:
            payee_id, label, categories = f"name:{name}", payment["party"], []
        payee = payees.setdefault(payee_id, {"id": payee_id, "name": label, "categories": categories, "payments": []})
        payee["payments"].append(payment)
    for payee in payees.values():
        payee["cents"] = sum(payment["cents"] for payment in payee["payments"])
    return list(payees.values())


def net_worth(database):
    accounts = accounts_overview(database)
    groups = []
    for name, sources in NET_WORTH_GROUPS.items():
        members = [
            {"source": account["source"], "bank": account["bank"], "is_joint": "," in (account["name"] or ""), "cents": account["balance"] or 0}
            for account in accounts
            if account["source"] in sources
        ]
        if members:
            groups.append({"name": name, "cents": sum(account["cents"] for account in members), "accounts": members})
    return {"cents": sum(group["cents"] for group in groups), "groups": groups}


def income(payees, months):
    payers = [payee for payee in payees if payee["cents"] > 0]
    totals = {month: 0 for month in months}
    for payer in payers:
        for payment in payer["payments"]:
            totals[month_start(payment["date"])] += payment["cents"]
    last_month = months[-1]
    received = [
        {"name": payer["name"], "cents": sum(payment["cents"] for payment in payer["payments"] if month_start(payment["date"]) == last_month)}
        for payer in payers
    ]
    lowest, highest = min(months, key=totals.get), max(months, key=totals.get)
    return {
        "average": round(sum(totals.values()) / len(months)),
        "lowest": {"month": f"{lowest:%Y-%m}", "cents": totals[lowest]},
        "highest": {"month": f"{highest:%Y-%m}", "cents": totals[highest]},
        "last_month": {
            "month": f"{last_month:%Y-%m}",
            "cents": totals[last_month],
            "payers": sorted((payer for payer in received if payer["cents"]), key=lambda payer: -payer["cents"]),
        },
    }


def recurring_series(payments, find, today):
    costs_per_beneficiary = {}
    for payment in payments:
        if payment["cents"] < 0 and not is_bill(payment):
            beneficiary_id = find(payment["party"], None, payment["description"])
            costs_per_beneficiary.setdefault(beneficiary_id, []).append({**payment, "line": None})
    return [
        {
            **recurring,
            "beneficiary_id": beneficiary_id,
            "payment_ids": {
                cost["id"]
                for cost in costs
                if cost["can_recur"]
                and cost["party"].lower() == recurring["party"].lower()
                and (recurring["is_varying"] or cost["cents"] == recurring["cents"])
            },
        }
        for beneficiary_id, costs in costs_per_beneficiary.items()
        for recurring in find_recurring(costs, today, True)
    ]


def fixed_costs(series, beneficiaries):
    monthly = []
    for recurring in series:
        if recurring["is_active"]:
            per_month = WEEKS_PER_MONTH / recurring["weeks"] if recurring["weeks"] else 1 / recurring["months"]
            beneficiary_id = recurring["beneficiary_id"]
            name = beneficiaries[beneficiary_id]["name"] if beneficiary_id else recurring["party"]
            monthly.append({"name": name, "period": recurring["period"], "cents": round(recurring["cents"] * per_month)})
    return {"cents": sum(payment["cents"] for payment in monthly), "payments": sorted(monthly, key=lambda payment: payment["cents"])}


def split_expenses(payee, recurring_ids):
    recurring = sum(payment["cents"] for payment in payee["payments"] if payment["id"] in recurring_ids)
    incidental = min(0, payee["cents"] - recurring)
    return {"all": payee["cents"], "recurring": payee["cents"] - incidental, "incidental": incidental}


def expenses(database, paid, kind, month_count):
    payees = [{**payee, "cents": payee["expenses"][kind]} for payee in paid if payee["expenses"][kind]]
    categories = [
        {**category, "payees": [payee for payee in payees if category["name"] in payee["categories"]]} for category in list_categories(database)
    ]
    uncategorized = {"name": None, "description": None, "payees": [payee for payee in payees if not payee["categories"]]}
    totals = [
        {
            "name": category["name"],
            "description": category["description"],
            "payees": len(category["payees"]),
            "cents": round(sum(payee["cents"] for payee in category["payees"]) / month_count),
        }
        for category in [*categories, uncategorized]
        if category["payees"]
    ]
    return {
        "cents": round(sum(payee["cents"] for payee in payees) / month_count),
        "categories": sorted(totals, key=lambda category: (category["name"] is None, category["cents"])),
    }


def trading212_value(database, day):
    fills = [
        {"ticker": ticker, "quantity": quantity, "date": date.fromisoformat(filled_at[:10]), "net_value": json.loads(raw)["fill"]["walletImpact"]["netValue"]}
        for ticker, quantity, filled_at, raw in database.execute("SELECT ticker, quantity, filled_at, raw FROM trading212_fills")
    ]
    value = database.execute(
        "SELECT (SELECT COALESCE(SUM(amount_cents), 0) FROM transactions WHERE account_id = 'trading212' AND booking_date <= :day) "
        "+ (SELECT COALESCE(SUM(amount_cents), 0) FROM trading212_dividends WHERE paid_on <= :day)",
        {"day": day.isoformat()},
    ).fetchone()[0]
    held = {}
    for fill in fills:
        if fill["date"] <= day:
            value -= (100 if fill["quantity"] > 0 else -100) * fill["net_value"]
            held[fill["ticker"]] = held.get(fill["ticker"], 0) + fill["quantity"]
    rate = database.execute("SELECT rate FROM usd_per_eur WHERE date <= ? ORDER BY date DESC LIMIT 1", (day.isoformat(),)).fetchone()
    is_estimate = False
    for ticker, quantity in held.items():
        if abs(quantity) < 1e-9:
            continue
        price = database.execute(
            "SELECT close FROM prices WHERE ticker = ? AND date BETWEEN ? AND ? ORDER BY date DESC LIMIT 1",
            (ticker, (day - RECENT_PRICE).isoformat(), day.isoformat()),
        ).fetchone()
        if price and rate:
            value += quantity * price[0] / rate[0] * 100
        else:
            trade = min((fill for fill in fills if fill["ticker"] == ticker), key=lambda fill: abs(fill["date"] - day))
            value += quantity * abs(trade["net_value"] / trade["quantity"]) * 100
            is_estimate = True
    return round(value), is_estimate


def trading212_growth(database, today):
    balance = database.execute("SELECT amount_cents FROM balances WHERE account_id = 'trading212' ORDER BY date DESC LIMIT 1").fetchone()
    deposits = [
        (date.fromisoformat(booking_date), cents)
        for booking_date, cents in database.execute(
            "SELECT booking_date, amount_cents FROM transactions WHERE account_id = 'trading212' AND description IN ('DEPOSIT', 'WITHDRAW')"
        )
    ]
    if balance is None or not deposits:
        return None
    since = add_months(today, -MEASURED_MONTHS)
    first_deposit = min(day for day, _ in deposits)
    if first_deposit > since:
        since, start_value, is_estimate = first_deposit, 0, False
    else:
        start_value, is_estimate = trading212_value(database, since)
        deposits = [(day, cents) for day, cents in deposits if day > since]
    days = (today - since).days
    if not days:
        return None
    invested = start_value + sum(cents * (today - day).days / days for day, cents in deposits)
    if invested <= 0:
        return None
    gained = balance[0] - start_value - sum(cents for _, cents in deposits)
    return {"growth": gained / invested, "gained": gained, "since": since.isoformat(), "is_estimate": is_estimate}


def overview(database, today):
    month_count = measured_months(database, today)
    months = [month_start(today, offset) for offset in range(-month_count, 0)]
    find = beneficiary_finder(database)
    beneficiaries = read_beneficiaries(database)
    payments = load_payments(database)
    measured = [payment for payment in payments if months[0] <= payment["date"] < month_start(today)]
    payees = group_by_payee(measured, find, beneficiaries)
    series = recurring_series(payments, find, today)
    recurring_ids = set().union(
        *(recurring["payment_ids"] for recurring in series if recurring["is_active"] or len(recurring["payment_ids"]) >= ENDED_SERIES_MINIMUM_PAYMENTS)
    )
    paid = [
        {**payee, "expenses": split_expenses(payee, recurring_ids)}
        for payee in sorted(payees, key=lambda payee: payee["cents"])
        if payee["cents"] < 0
    ]
    return {
        "period": {"from": f"{months[0]:%Y-%m}", "to": f"{months[-1]:%Y-%m}", "months": month_count},
        "net_worth": net_worth(database),
        "income": income(payees, months),
        "fixed_costs": fixed_costs(series, beneficiaries),
        "trading212": trading212_growth(database, today),
        "expenses": {kind: expenses(database, paid, kind, month_count) for kind in EXPENSE_KINDS},
        "beneficiaries": [
            {
                "id": payee["id"],
                "name": payee["name"],
                "categories": payee["categories"],
                "cents": round(payee["cents"] / month_count),
                "recurring": round(payee["expenses"]["recurring"] / month_count),
                "incidental": round(payee["expenses"]["incidental"] / month_count),
            }
            for payee in paid
        ],
    }


def payee_payments(database, payee_id, today):
    payments = load_payments(database)
    payees = group_by_payee(payments, beneficiary_finder(database), read_beneficiaries(database))
    payee = next((payee for payee in payees if payee["id"] == payee_id), None)
    if payee is None:
        raise ValueError("unknown payee")
    return {
        "name": payee["name"],
        "from": min(payment["date"] for payment in payments).isoformat(),
        "to": today.isoformat(),
        "payments": [
            {"date": payment["date"].isoformat(), "cents": payment["cents"], "party": payment["party"]}
            for payment in sorted(payee["payments"], key=lambda payment: payment["date"])
        ],
    }
