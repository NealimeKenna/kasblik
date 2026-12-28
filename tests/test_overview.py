import json
from datetime import date

import pytest

from conftest import add_account, add_transaction
from kasblik.beneficiaries import create_categories, import_beneficiaries
from kasblik.overview import overview, payee_payments

TODAY = date(2026, 7, 15)


@pytest.fixture
def bank(database):
    add_account(database, "main", "NL00TEST0000000001", "J. Doe")
    add_transaction(database, "main", "2025-01-01", -100, "Old shop")
    return database


def label(database, name, bank_names, *categories):
    known = {row[0] for row in database.execute("SELECT name FROM categories")}
    new = [{"name": category, "description": category} for category in categories if category not in known]
    if new:
        create_categories(database, new)
    import_beneficiaries(database, [{"name": name, "bank_names": bank_names, "categories": list(categories)}])


def category_cents(result):
    return {category["name"]: category["cents"] for category in result["expenses"]["all"]["categories"]}


def test_income_is_averaged_per_month_with_lowest_and_highest(bank):
    for month in range(7, 13):
        add_transaction(bank, "main", f"2025-{month:02}-25", 200000, "Employer")
    for month in range(1, 7):
        add_transaction(bank, "main", f"2026-{month:02}-25", 300000, "Employer")
    add_transaction(bank, "main", "2026-05-28", 120000, "Employer")
    add_transaction(bank, "main", "2026-07-10", 999900, "Employer")
    income = overview(bank, TODAY)["income"]
    assert income["average"] == (6 * 200000 + 6 * 300000 + 120000) / 12
    assert income["lowest"]["cents"] == 200000
    assert income["highest"] == {"month": "2026-05", "cents": 420000}


def test_last_income_lists_everything_received_in_the_last_full_month(bank):
    add_transaction(bank, "main", "2026-06-25", 300000, "Employer")
    add_transaction(bank, "main", "2026-06-03", 5000, "Tax office")
    add_transaction(bank, "main", "2026-07-03", 7000, "Tax office")
    assert overview(bank, TODAY)["income"]["last_month"] == {
        "month": "2026-06",
        "cents": 305000,
        "payers": [{"name": "Employer", "cents": 300000}, {"name": "Tax office", "cents": 5000}],
    }


def test_refunds_lower_expenses_and_are_not_income(bank):
    add_transaction(bank, "main", "2026-03-01", -36000, "Webshop")
    add_transaction(bank, "main", "2026-04-01", 12000, "Webshop")
    result = overview(bank, TODAY)
    assert result["income"]["average"] == 0
    assert result["expenses"]["all"]["cents"] == -2000
    assert result["beneficiaries"] == [{"id": "name:webshop", "name": "Webshop", "categories": [], "cents": -2000, "recurring": 0, "incidental": -2000}]


def test_beneficiary_counts_fully_in_each_category_but_once_in_the_total(bank):
    add_transaction(bank, "main", "2026-03-01", -12000, "SHOP 123")
    add_transaction(bank, "main", "2026-04-01", -12000, "Shop 456")
    add_transaction(bank, "main", "2026-04-01", -1200, "Kiosk")
    label(bank, "Shop", ["shop 123", "shop 456"], "Groceries", "Home")
    result = overview(bank, TODAY)
    assert category_cents(result) == {"Groceries": -2000, "Home": -2000, None: -100}
    assert result["expenses"]["all"]["cents"] == -2100
    assert result["beneficiaries"] == [
        {"id": "beneficiary:1", "name": "Shop", "categories": ["Groceries", "Home"], "cents": -2000, "recurring": 0, "incidental": -2000},
        {"id": "name:kiosk", "name": "Kiosk", "categories": [], "cents": -100, "recurring": 0, "incidental": -100},
    ]


def test_short_history_is_averaged_over_the_months_there_are(database):
    add_account(database, "main", "NL00TEST0000000001", "J. Doe")
    add_transaction(database, "main", "2026-04-20", -5000, "Shop")
    add_transaction(database, "main", "2026-05-10", -3000, "Shop")
    add_transaction(database, "main", "2026-06-10", -5000, "Shop")
    result = overview(database, TODAY)
    assert result["period"] == {"from": "2026-05", "to": "2026-06", "months": 2}
    assert result["expenses"]["all"]["cents"] == -4000


def test_fixed_costs_spread_longer_periods_and_leave_out_investments_and_savings(bank):
    add_account(bank, "savings", "NL00TEST0000000002", "Savings account", "savings")
    add_transaction(bank, "savings", "2026-01-03", 20000, "J. Doe")
    bank.execute("INSERT INTO balances VALUES ('savings', '2026-01-03', 20000, 'EUR')")
    for month in range(1, 8):
        add_transaction(bank, "main", f"2026-{month:02}-01", -100000, "Landlord")
        add_transaction(bank, "main", f"2026-{month:02}-02", -30000, "Trading 212")
        to_savings = {"creditor_account": {"iban": "NL00TEST0000000002"}}
        add_transaction(bank, "main", f"2026-{month:02}-03", -20000, "J. Doe savings", to_savings)
    add_transaction(bank, "main", "2025-03-05", -12000, "Insurer")
    add_transaction(bank, "main", "2026-03-05", -12000, "Insurer")
    fixed_costs = overview(bank, TODAY)["fixed_costs"]
    assert fixed_costs["cents"] == -101000
    assert [(payment["name"], payment["cents"]) for payment in fixed_costs["payments"]] == [("Landlord", -100000), ("Insurer", -1000)]


def test_subscriptions_through_one_payment_company_are_told_apart_by_description(bank):
    for month in range(1, 8):
        add_transaction(bank, "main", f"2026-{month:02}-01", -1100, "PAYWELL", description=f"AB{month} Music Stream")
        add_transaction(bank, "main", f"2026-{month:02}-02", -500, "PAYWELL", description=f"CD{month} Photo Cloud")
    create_categories(bank, [{"name": "Subscriptions", "description": "Made-up subscriptions"}])
    rule = {"bank_name": "PAYWELL", "description": "*music stream"}
    import_beneficiaries(bank, [{"name": "Music Stream", "description_rules": [rule], "categories": ["Subscriptions"]}])
    result = overview(bank, TODAY)
    assert [(payment["name"], payment["cents"]) for payment in result["fixed_costs"]["payments"]] == [("Music Stream", -1100), ("PAYWELL", -500)]
    assert category_cents(result) == {"Subscriptions": -550, None: -250}


def test_payments_to_the_household_are_not_expenses(database):
    add_account(database, "joint", "NL00TEST0000000001", "J. Doe,A. Doe")
    add_transaction(database, "joint", "2025-01-01", -100, "Old shop")
    add_transaction(database, "joint", "2026-03-01", -50000, "A. Doe")
    assert overview(database, TODAY)["expenses"]["all"]["cents"] == 0


def test_card_bill_counts_only_for_what_imported_purchases_do_not_explain(bank):
    add_account(bank, "card", None, "Credit card", "card")
    add_transaction(bank, "main", "2026-04-05", -30000, "Incasso creditcard")
    add_transaction(bank, "card", "2026-03-10", -24000, "Hotel", {"bank_transaction_code": {"description": "Purchase"}})
    result = overview(bank, TODAY)
    assert result["expenses"]["all"]["cents"] == -2500
    assert {(payee["name"], payee["cents"]) for payee in result["beneficiaries"]} == {("Hotel", -2000), ("Incasso creditcard", -500)}


def test_net_worth_adds_cash_and_investments(bank):
    add_account(bank, "trading212", None, "Invest", "trading212")
    bank.execute("INSERT INTO balances VALUES ('main', '2026-07-14', 10000, 'EUR'), ('trading212', '2026-07-14', 30000, 'EUR')")
    net_worth = overview(bank, TODAY)["net_worth"]
    assert net_worth["cents"] == 40000
    assert [(group["name"], group["cents"]) for group in net_worth["groups"]] == [("Cash", 10000), ("Investments", 30000)]


def invest(database, balance, deposits, fills):
    add_account(database, "trading212", None, "Invest", "trading212")
    database.execute("INSERT INTO balances VALUES ('trading212', '2026-07-15', ?, 'EUR')", (balance,))
    for day, cents in deposits:
        add_transaction(database, "trading212", day, cents, None, {"type": "DEPOSIT"}, description="DEPOSIT")
    for number, (ticker, day, quantity, net_value) in enumerate(fills):
        raw = json.dumps({"fill": {"walletImpact": {"netValue": net_value}}})
        database.execute("INSERT INTO trading212_fills VALUES (?, ?, ?, ?, ?)", (f"f{number}", ticker, quantity, f"{day}T10:00:00Z", raw))


def test_growth_does_not_count_deposits(bank):
    invest(bank, 160000, [("2025-01-10", 100000), ("2026-07-15", 50000)], [("AAA", "2025-01-10", 10, 1000)])
    bank.execute("INSERT INTO prices VALUES ('AAA', '2025-07-15', 110)")
    bank.execute("INSERT INTO usd_per_eur VALUES ('2025-07-15', 1.1)")
    growth = overview(bank, TODAY)["trading212"]
    assert growth["growth"] == pytest.approx(0.10)
    assert (growth["gained"], growth["since"], growth["is_estimate"]) == (10000, "2025-07-15", False)


def test_growth_uses_own_trades_for_holdings_without_prices(bank):
    invest(bank, 150000, [("2025-01-10", 100000)], [("BBB", "2025-01-10", 5, 500), ("BBB", "2025-07-20", 1, 120)])
    growth = overview(bank, TODAY)["trading212"]
    assert growth["is_estimate"]
    assert growth["growth"] == pytest.approx(150000 / (5 * 12000 + 50000) - 1)


def test_growth_of_a_younger_account_starts_at_its_first_deposit(bank):
    invest(bank, 110000, [("2026-01-15", 100000)], [])
    growth = overview(bank, TODAY)["trading212"]
    assert (growth["since"], growth["growth"]) == ("2026-01-15", pytest.approx(0.10))


def split_of(result, name):
    [payee] = [payee for payee in result["beneficiaries"] if payee["name"] == name]
    return payee["cents"], payee["recurring"], payee["incidental"]


def test_expenses_split_into_recurring_and_incidental(bank):
    for month in range(1, 7):
        add_transaction(bank, "main", f"2026-{month:02}-01", -12000, "Gym")
    add_transaction(bank, "main", "2026-03-14", -2400, "Gym")
    add_transaction(bank, "main", "2026-03-20", -3600, "Kiosk")
    label(bank, "Gym", ["gym"], "Sport")
    result = overview(bank, TODAY)
    assert split_of(result, "Gym") == (-6200, -6000, -200)
    assert split_of(result, "Kiosk") == (-300, 0, -300)
    assert {kind: expenses["cents"] for kind, expenses in result["expenses"].items()} == {"all": -6500, "recurring": -6000, "incidental": -500}
    assert [(category["name"], category["cents"]) for category in result["expenses"]["recurring"]["categories"]] == [("Sport", -6000)]
    assert [(category["name"], category["cents"]) for category in result["expenses"]["incidental"]["categories"]] == [("Sport", -200), (None, -300)]


def test_old_price_stays_recurring_after_a_change(bank):
    for month in range(8, 13):
        add_transaction(bank, "main", f"2025-{month:02}-01", -1200, "Streaming")
    for month in range(1, 8):
        add_transaction(bank, "main", f"2026-{month:02}-01", -2400, "Streaming")
    assert split_of(overview(bank, TODAY), "Streaming") == (-1700, -1700, 0)


def test_two_equal_payments_long_ago_are_incidental(bank):
    add_transaction(bank, "main", "2025-10-01", -1200, "Museum")
    add_transaction(bank, "main", "2025-11-01", -1200, "Museum")
    assert split_of(overview(bank, TODAY), "Museum") == (-200, 0, -200)


def test_refunds_lower_incidental_expenses_before_recurring_ones(bank):
    for month in range(1, 7):
        add_transaction(bank, "main", f"2026-{month:02}-01", -12000, "Phone")
    add_transaction(bank, "main", "2026-03-14", -2400, "Phone")
    add_transaction(bank, "main", "2026-04-14", 3600, "Phone")
    assert split_of(overview(bank, TODAY), "Phone") == (-5900, -5900, 0)


def test_payee_payments_cover_all_history_under_every_bank_name(bank):
    add_transaction(bank, "main", "2026-07-10", -700, "Shop 456")
    add_transaction(bank, "main", "2025-02-01", -500, "SHOP 123")
    add_transaction(bank, "main", "2026-04-01", 200, "Shop 456")
    add_transaction(bank, "main", "2026-05-01", -300, "Shop 456")
    add_transaction(bank, "main", "2026-04-01", -900, "Kiosk")
    label(bank, "Shop", ["shop 123", "shop 456"], "Groceries")
    [shop] = [payee for payee in overview(bank, TODAY)["beneficiaries"] if payee["name"] == "Shop"]
    assert payee_payments(bank, shop["id"], TODAY) == {
        "name": "Shop",
        "from": "2025-01-01",
        "to": "2026-07-15",
        "payments": [
            {"date": "2025-02-01", "cents": -500, "party": "SHOP 123"},
            {"date": "2026-04-01", "cents": 200, "party": "Shop 456"},
            {"date": "2026-05-01", "cents": -300, "party": "Shop 456"},
            {"date": "2026-07-10", "cents": -700, "party": "Shop 456"},
        ],
    }


def test_payments_of_an_unknown_payee_are_refused(bank):
    with pytest.raises(ValueError, match="unknown payee"):
        payee_payments(bank, "name:nobody", TODAY)


def test_empty_database_has_an_overview(database):
    result = overview(database, TODAY)
    assert (result["net_worth"]["cents"], result["trading212"], result["beneficiaries"]) == (0, None, [])
