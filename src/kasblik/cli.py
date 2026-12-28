import io
import json
import os
import sys
from datetime import date
from importlib.metadata import version

from kasblik.bank_report import bank_codes_report
from kasblik.config import load_config
from kasblik.database import open_database
from kasblik.enable_banking import connect, finish
from kasblik.forecast import HISTORY_MONTHS, budget_line_details, build_forecast, what_if
from kasblik.importers import IMPORTERS, decode_csv, import_csv
from kasblik.mcp_server import serve as serve_mcp
from kasblik.one_offs import ONE_OFF_LEVEL_MONTHS
from kasblik.queries import accounts_overview, checked_deposit, timeline
from kasblik.region import country_of
from kasblik.server import DASHBOARD_PORT, serve_dashboard
from kasblik.sync import sync

USAGE = f"""Track spending on your bank accounts (PSD2 via Enable Banking) and Trading 212 and forecast it.

  kasblik connect BANK [COUNTRY]  start the bank login (PSD2 via Enable Banking), country defaults to yours
  kasblik finish REDIRECT_URL     finish the login with the URL the bank sent you back to, then sync it
  kasblik sync                    fetch new transactions and balances from all accounts
  kasblik accounts                list connected accounts and when their consent ends
  kasblik import CSV_FILE         add older bank history from a CSV download (only the days before the bank
                                  connection's first transaction) or credit card transactions; supported:
                                  {', '.join(importer.name for importer in IMPORTERS)}
  kasblik forecast [MONTHS]       recurring payments and the expected balance per month, 6 months by default
  kasblik dashboard [PORT]        open the dashboard in the browser (http://localhost:8770, has a Sync button), Ctrl+C stops it;
                                  syncs first when the last sync is more than 12 hours ago; --no-browser only serves it
  kasblik bank-codes              the payment types your banks send, without amounts or names, for a bank report
  kasblik --version               the installed version

For scripts and AI agents (JSON on stdout, amounts in integer cents, negative is money going out):
  kasblik accounts --json         accounts with balance, consent end and last transaction
  kasblik forecast [MONTHS] --json  the full forecast the dashboard shows
  kasblik timeline FROM TO [day|week|month]  money in and out, balance and investments per period
  kasblik what-if CENTS           a different investment deposit per month, after 1, 5 and 10 years
  kasblik budget-line INDEX       one budget line's monthly amounts and matched transactions
  kasblik mcp                     run as an MCP server on stdin and stdout, for agents that support MCP

Transfers between your own accounts are left out. Trading 212 deposits count as money leaving the bank.
Recurring: two payments with the same counterparty and amount, two weeks, a month, a quarter or a year
apart on the same date (3 days margin, a month for yearly). A monthly bill that changes amount counts after
3 payments, at its average over the last year. It stops when the next one doesn't arrive on time. Card and cash payments
never count (from the bank's payment type), nor shops: unrecognised payments without an account number at mostly different amounts.
Budget (edit it in the dashboard): from its start month (its own, or the budget's) each line counts at its budgeted amount until its
payments recur, then at the actual amount. A line with an end month stops after it, recurring payments matched to it too.
Extra pay (holiday pay, 13th month): every month in which past salary payers paid at least 20% extra (median
over the years), at that share of the salary. In the Netherlands 8% of a year's salary in May until the history has a May.
Planned purchases (add them in the dashboard): large one-offs you know are coming, in their month or spread evenly
up to an end month. Payments matching their words (from the day you add one) count against them and stay out of the
one-off allowance. If the last month passes with money not matched, it stays in the forecast for tomorrow until you
mark it paid or move it.
Everything else is a one-off: forecast as your last 3 years of one-off spending minus money back per month (payments
with the joint account's other holder and purchases ticked as one-time left out), spread over the calendar
months like in past years (the median share per month, so one big purchase doesn't set the pattern).
Trading 212 grows at its stocks' past yearly return (time-weighted, so deposit timing doesn't count), plus recurring deposits (which leave the bank forecast).
The dashboard shades the likely range around it: where 8 in 10 outcomes land, from how much its value moved day to day.
Its past value uses Tiingo closing prices for US stocks and ECB EUR/USD rates (tiingo_api_key in the config).

Config:   ~/.config/kasblik/config.json (country, two letters, set at setup or taken from your IBANs;
          locale and currency follow from it unless you set "locale" or "currency" yourself;
          "dashboard_addresses": host names an HTTPS proxy such as tailscale serve reaches the dashboard on)
Settings: ~/.config/kasblik/settings.json (what the forecast includes, toggle them in the dashboard)
Budget:   ~/.config/kasblik/budget.json
Planned:  ~/.config/kasblik/planned.json
Database: ~/.local/share/kasblik/finance.db
Set KASBLIK_HOME to keep config and data in another folder instead (its config/ and data/), for
example the demo: demo/make-demo-data, then KASBLIK_HOME=demo/home ./kasblik dashboard 8771"""


def print_json(data):
    print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


def list_accounts(database):
    for account in database.execute("SELECT * FROM accounts ORDER BY bank, name"):
        consent = f"consent until {account['consent_valid_until'][:10]}" if account["consent_valid_until"] else ""
        print(f"{account['bank']:<12} {account['name'] or '':<24} {account['iban'] or '':<22} {consent}")


def print_forecast(forecast):
    print("Recurring payments\n")
    for payment in forecast["recurring"]:
        print(f"  {payment['party'][:34]:<34} {payment['period']:<9} {payment['cents'] / 100:>10.2f}  last {payment['last_date']}")
    if forecast["budget"]["start_month"]:
        print(f"\nBudget from {forecast['budget']['start_month']}")
    if forecast["planned"]:
        print("\nPlanned purchases\n")
    for purchase in forecast["planned"]:
        period = f"{purchase['month']} to {purchase['until']}" if purchase["until"] else purchase["month"]
        print(f"  {purchase['name'][:34]:<34} {period:<18} {purchase['cents'] / 100:>10.2f}  still {purchase['remaining'] / 100:.2f}, {purchase['status']}")
    print(
        f"\nOne-off spending: {forecast['one_off_spending_average'] / 100:.2f} per month over the last {HISTORY_MONTHS} months, "
        f"forecast at {forecast['one_off_season']['monthly'] / 100:.2f} (last {ONE_OFF_LEVEL_MONTHS} months) shaped by "
        f"{forecast['one_off_season']['years']} years of history"
    )
    investments = forecast["investments"]
    print(f"Bank balance now: {forecast['balance'] / 100:.2f}")
    print(f"Trading 212 now: {investments['value'] / 100:.2f}, grows {investments['portfolio_annual'] * 100:.1f}% per year, your return {investments['annual'] * 100:.1f}% since {investments['since']}\n")
    print(f"  {'month':<8} {'in':>10} {'out':>10} {'net':>10} {'balance':>10} {'trading 212':>12}")
    for month in forecast["projection"]:
        print(
            f"  {month['month']}  {month['money_in'] / 100:>10.2f} {month['money_out'] / 100:>10.2f} "
            f"{month['net'] / 100:>10.2f} {month['balance'] / 100:>10.2f} {month['investment_value'] / 100:>12.2f}"
        )


def main():
    arguments = sys.argv[1:]
    if not arguments or arguments[0] in ("-h", "--help"):
        sys.exit(USAGE)
    if arguments == ["--version"]:
        print(f"kasblik {version('kasblik')}")
        return
    wants_json = "--json" in arguments
    opens_browser = "--no-browser" not in arguments
    arguments = [argument for argument in arguments if argument not in ("--json", "--no-browser")]
    config = load_config()
    database = open_database()
    try:
        match arguments:
            case ["connect", bank]:
                country = country_of(config, database)
                if country is None:
                    sys.exit("No country known yet: kasblik connect BANK COUNTRY")
                connect(config, bank, country)
            case ["connect", bank, country]:
                connect(config, bank, country.upper())
            case ["finish", redirect_url]:
                finish(config, database, redirect_url)
            case ["sync"]:
                sync(config, database)
            case ["accounts"] if wants_json:
                print_json(accounts_overview(database))
            case ["accounts"]:
                list_accounts(database)
            case ["import", path]:
                with open(path, "rb") as file:
                    import_csv(database, io.StringIO(decode_csv(file.read()), newline=""), os.path.basename(path))
            case ["forecast", *months] if len(months) <= 1:
                forecast = build_forecast(database, int(months[0]) if months else 6)
                print_json(forecast) if wants_json else print_forecast(forecast)
            case ["timeline", start, end, *granularity] if len(granularity) <= 1:
                print_json(timeline(database, date.fromisoformat(start), date.fromisoformat(end), granularity[0] if granularity else "month"))
            case ["what-if", cents]:
                print_json(what_if(database, checked_deposit(int(cents))))
            case ["budget-line", index]:
                print_json(budget_line_details(database, int(index)))
            case ["mcp"]:
                serve_mcp()
            case ["dashboard"]:
                serve_dashboard(DASHBOARD_PORT, opens_browser)
            case ["dashboard", port]:
                serve_dashboard(int(port), opens_browser)
            case ["bank-codes"]:
                print(bank_codes_report(database))
            case _:
                sys.exit(USAGE)
    except ValueError as error:
        sys.exit(f"kasblik: {error}")
