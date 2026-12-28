# Kasblik

*Say "KAHS-blick". Dutch for a look at your cash, and a cash tin.*

[![Tests](https://github.com/NealimeKenna/kasblik/actions/workflows/tests.yml/badge.svg)](https://github.com/NealimeKenna/kasblik/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
[![License: PolyForm Noncommercial](https://img.shields.io/badge/license-PolyForm%20Noncommercial-blue)](https://github.com/NealimeKenna/kasblik/blob/main/LICENSE)

A personal finance dashboard that runs on your own PC. It reads your bank accounts and your
investments, shows where your money goes, and forecasts your balance and net worth months
and years ahead.

![Dashboard overview with net worth, monthly averages and charts](https://raw.githubusercontent.com/NealimeKenna/kasblik/main/docs/screenshots/overview.jpg)

*All screenshots show the made-up demo household from [`demo/make-demo-data`](#try-it-with-demo-data).*

- **Your own data, on your own machine.** Bank data comes in through PSD2 open banking
  (Enable Banking), investments through the platform's own API. Everything is stored locally
  in SQLite; nothing is sent anywhere except the requests to those services and the price
  sources.
- **A forecast you can follow.** Every number can be traced back: tiles break down on hover,
  every budget line has a details view with its transactions, and each part of the forecast
  can be switched off to see what it adds.
- **Made in the Netherlands, set up for Europe.** Tested with ING (including the joint
  account and credit card) and Revolut. Amounts follow your country's format and currency,
  and extra pay like holiday pay or a 13th month is learned from your salary history. Other
  banks and countries work through the same connection but are untested (beta).
- **Investments in the same forecast.** Your portfolio's value, deposits and dividends sit next
  to your bank accounts, and its expected growth is part of your net worth forecast.

## What it connects to

| | Supported | Status |
|---|---|---|
| **Banks** | Most European banks, through PSD2 open banking via [Enable Banking](https://enablebanking.com) | Tested with ING and Revolut; other banks beta |
| **Investment platforms** | Trading 212 (Invest and Stocks ISA accounts) | Tested. More platforms can be added |
| **CSV imports** | ING account history and credit card, Rabobank savings account and credit card | Tested |
| **Prices** | [Tiingo](https://www.tiingo.com) closing prices (US stocks), ECB exchange rates | For the history of your investment value |

Is your bank, platform or CSV format missing or not working right? See
[CONTRIBUTING.md](https://github.com/NealimeKenna/kasblik/blob/main/CONTRIBUTING.md) for how to report it without sharing your financial data.

## Quick start

You need Python 3.11 or newer. The first start prepares everything (about a minute), then
opens the dashboard in your browser with a short setup: connect your bank, optionally add
your investment platform, optionally import older history. After that, starting it simply opens your
dashboard.

| System | Status | Start it |
|---|---|---|
| **Linux** | Tested | Run `./start` in a terminal in this folder. `./start --add-to-menu` adds "Kasblik" to your application menu, so you can start it without a terminal next time. |
| **macOS** | Beta, untested | Double-click `start.command` (the first time: right-click, Open, because it's not signed). Needs macOS 12.3 or newer and Python 3.11+ from [python.org](https://www.python.org/downloads/) or Homebrew; the Python that comes with macOS is too old. |
| **Windows** | Beta, untested | Double-click `start.bat`. Install Python 3.11+ from [python.org](https://www.python.org/downloads/) first and tick "Add python.exe to PATH". |

macOS and Windows support is new and hasn't been tried on a real machine yet. If something
doesn't work there, please report what the window says.

**As a command**, if you use [uv](https://docs.astral.sh/uv/) or pipx: `uv tool install .` or
`pipx install .` in this folder installs `kasblik` with its own Python environment
(uv also fetches a suitable Python if you don't have one). Then `kasblik dashboard`
starts it from anywhere. Your data stays in the same place either way.

## Contents

- [What it connects to](#what-it-connects-to)
- [Quick start](#quick-start)
- [What it shows](#what-it-shows)
- [How the forecast works](#how-the-forecast-works)
- [Try it with demo data](#try-it-with-demo-data)
- [Setup](#setup)
- [Use](#use)
- [Files](#files)
- [With an AI agent](#with-an-ai-agent)
- [Limitations](#limitations)
- [Development](#development)
- [License](#license)

## What it shows

**Net worth and the next 12 months.** Net worth split into cash and investments per account,
and six tiles with what a month looks like on average over the coming year: fixed income,
fixed costs, one-off spending, what you keep, investment growth and dividends, each next to
the same figure for the past 12 months. Hover or tab to a tile for its breakdown.

![Fixed costs tile with its breakdown per budget line and payment](https://raw.githubusercontent.com/NealimeKenna/kasblik/main/docs/screenshots/tile-breakdown.png)

**Charts over any period.** Bank and total balance, money in and out, investment value
against what you put in, and dividends, actual and forecast, by day, week or month. The
investment forecast and the total carry a shaded *likely range*: where 8 in 10 outcomes
land, based on how much the portfolio moved day to day. Every chart has a table view.

**Budget, what-if and the details behind the forecast.** The budget shows one compact line
per item with what the forecast uses, this month and the recent average; the pencil opens it
to edit. Below it, "Payments" lists what repeats and lets you mark a new payment as
repeating, and "One-offs" shows the largest recent ones and lets you tick big purchases as
one-time. The what-if
slider tries a different investment deposit per month and shows bank, investments and net
worth after 1, 5 and 10 years, plus the lowest bank balance on the way. It's the forecast's
math, not advice.

![What-if slider, budget lines and the forecast details blocks](https://raw.githubusercontent.com/NealimeKenna/kasblik/main/docs/screenshots/what-if-budget-details.jpg)

**Every budget line has a details view** with its budget, what the forecast uses, the
averages, the amount per month over the last year and the transactions it matched. Its
name, amount, match words, start and end month and "paid by credit card" are edited there,
and the line can be removed. "Add line" opens the same view for a new line.

![Details of the Groceries budget line with its monthly amounts and transactions](https://raw.githubusercontent.com/NealimeKenna/kasblik/main/docs/screenshots/line-details.jpg)

**Planned purchases** are large one-offs you know are coming, like a renovation or a new car:
a name, an amount, a month, optionally spread evenly up to an end month, and match words.
Enter only what leaves your own accounts. Payments matching the words, from the day you add
one, count against it ("paid so far", "still to come") and stay out of the one-off allowance.
When its last month has passed and part isn't matched yet, the rest stays in the forecast for
tomorrow and the purchase asks you to mark it paid or move it. An amount starting with + is
money coming in, like a subsidy.

**Settings** (the cog at the top) has three tabs. *Display*: light, dark or follow the
system, and which blocks to show, saved per browser so a phone can show fewer.
*Forecast*: "Forecast includes" switches each part of the forecast on or off.
*Imports & connections*: CSV files, reconnecting or adding a bank, and adding or replacing
the Trading 212 and Tiingo keys.

The footer shows when you last synced, how far the history goes back, when bank access
ends and the accounts. Sync from there (it asks first and lists what it fetches), or jump
to Imports & connections.

### The overview page

A second page at `http://localhost:8770/overview/` shows where you stand instead of what's
ahead: net worth, average and last income, fixed costs, a year of Trading 212 growth, average
monthly expenses per category, and who gets your money, filtered by category. Averages cover
the last 12 full months. A beneficiary with several categories counts fully in each.
The expenses can be narrowed to recurring or incidental ones, for the categories and the list alike.
Select a beneficiary to see every payment to it by date, for all time, 3 years, 1 year or 3 months.

## How the forecast works

The forecast contains money that comes back, plus an allowance for one-offs. It runs per
day, so each payment lands on its own date.

1. **Recurring payments.** Two payments from the same account with the same counterparty and
   exactly the same amount, a month, a quarter, a year or two weeks apart on the same date
   (3 days margin, a month for yearly payments). A bill that changes amount, like a credit
   card, counts once its last 3 payments came monthly, at its average over the last year,
   unless a fixed amount from the same counterparty still runs. A recurring payment stops as
   soon as the next one is late. Card and cash payments never count: the bank's payment type
   tells (ISO 20022 codes, Revolut's codes, or the type's wording in Dutch, English, German,
   French or Spanish). For a bank whose types aren't recognised, a counterparty without an
   account number that's paid mostly different amounts counts as a shop and doesn't recur
   either. Without a counterparty name, ING's description is used with its period and dates
   cut off.
2. **Budget.** From its start month each line counts at its budgeted amount until its real
   payments recur, then at the actual amount. A line can have its own start month, for
   example a cost that only begins next year; otherwise the budget's start applies. Before
   its start, a line's non-recurring matched spending counts at its average over the last 3
   months. A line is linked to transactions by match words (a word in the counterparty name or description, in the same
   direction: costs match costs, income matches income). A line can have an end month, after
   which it stops, together with the recurring payments matched to it.
3. **Credit card.** The card bill from the bank is the total that's forecast. Lines marked
   "paid by credit card" are taken out of that bill so they count once. Investment deposits
   paid by card (no matching bank payment within 5 days) are taken out of the next bill too.
   With an imported card CSV, lines also match card payments and card-paid lines use their
   actual card amount; an older import never makes the total wrong. For a Rabobank card, the
   imported purchases count as spending on their own date, and the bills and top-ups they
   explain don't. A bill newer than the import counts only for what the import doesn't
   explain, and purchases that aren't billed yet leave the balance at the next bill.
4. **One-offs.** Spending that isn't recurring and matches no budget line, minus money that
   came back the same way (refunds, payment requests, gifts). Payments with the joint
   account's other holder are household transfers and left out, as are purchases of
   1,000 or more (in your currency) you tick as one-time. The level is the last 3 years' average per month,
   spread over the calendar like in past full years: each month's median share of its year,
   so one big purchase doesn't set the pattern.
5. **Planned purchases.** What's left of each is forecast in its month, or spread evenly
   over its months; the current month's share lands tomorrow. They count as one-off spending
   in the tiles. Payments they match aren't matched to budget lines.
6. **New payments.** Something new only counts as recurring after its second payment. You can
   mark it as repeating right away (every N weeks, months or years, optional end date); once
   it's detected normally, that takes over.
7. **Extra pay.** Holiday pay, a 13th month and similar: every month in which past salary
   payers paid at least 20% extra, as a share of their usual salary (median over the years),
   times the current salary. In the Netherlands, without a May in the history yet, the legal
   minimum of 8% of a year's salary in May.
8. **Investments.** Grow at what the holdings returned per year in the past, time-weighted
   (day by day, deposits left out, so lucky or unlucky deposit timing doesn't count), plus
   recurring deposits, which leave the bank forecast. Your own return (value against when
   money went in and out) is shown next to it.
9. **Transfers between your own accounts** (by IBAN, by a connected account's holder name such
   as an ING savings account, and anything to or from your investment platform) are left
   out on both sides.

Every part except recurring payments can be switched off in "Forecast includes"; the
command line follows the same settings.

**Past investment value.** Trading 212's API only gives today's value, so the history is
rebuilt from every order fill (shares held on each day), daily closing prices from Tiingo
(US stocks), the ECB's EUR/USD rate, and the uninvested cash. On days you held a stock without
known prices, the value is unknown. When that leaves nothing to measure, the forecast grows at
your own return instead and shows no likely range.

## Try it with demo data

`demo/make-demo-data` creates a made-up household with four years of history (salary with
holiday pay, rent, groceries, subscriptions, one-offs, a joint account and a small
portfolio) in `demo/home`, kept out of git. It needs no keys or bank accounts:

```sh
demo/make-demo-data
KASBLIK_HOME=demo/home ./kasblik dashboard 8771
```

`KASBLIK_HOME` points the app at another folder for its config and data. The
demo's Sync button doesn't work, as it has no connections.

## Setup

The start scripts and the setup page in the dashboard cover all of this; these are the details.

**What you need**

- Python 3.11 or newer
- An [Enable Banking](https://enablebanking.com) application in Production (free for your
  own linked accounts) with its private key. Register `https://localhost:8000/callback` as
  its redirect URL; it doesn't have to load.
- Optional, for investments: a Trading 212 API key and secret with read permissions (Invest
  or Stocks ISA account); without it, everything about investments is left out of the dashboard
- Optional: a free [Tiingo](https://www.tiingo.com) API key for the history of your investment value

**By hand**, without the start scripts:

```sh
python3 -m venv .venv
.venv/bin/pip install -e .
./kasblik dashboard
```

On Windows that's `py -m venv .venv`, `.venv\Scripts\pip install -e .` and
`.venv\Scripts\kasblik dashboard`.

The setup page saves the key as `~/.config/kasblik/APPLICATION_ID.pem` and the
settings in `~/.config/kasblik/config.json`, both readable only by you. You can also
write `config.json` yourself:

```json
{
  "country": "NL",
  "enable_banking_application_id": "APPLICATION_ID",
  "redirect_url": "https://localhost:8000/callback",
  "trading212_api_key": "",
  "trading212_api_secret": "",
  "tiingo_api_key": ""
}
```

`country` is the two-letter code of the country you live in (taken from your IBANs when
left out). The money format and currency follow from it; add `"locale": "en-IE"` or
`"currency": "GBP"` to choose them yourself.

**On your phone or another computer.** The dashboard only listens on `localhost` and
refuses other host names. To reach it from elsewhere, run it on an always-on machine with
`kasblik dashboard --no-browser` and put an HTTPS proxy in front that only your own devices
can reach, such as `tailscale serve --bg 8770`. Then add the proxy's host name to
`config.json`, for example `"dashboard_addresses": ["kasblik.example.ts.net"]`. The
dashboard has no login of its own, so never make it reachable from the internet.

## Use

```sh
./kasblik connect ING          # prints a login link
./kasblik finish 'https://localhost:8000/callback?state=ING&code=...'
./kasblik sync                 # fetch new transactions, balances, prices
./kasblik forecast 12          # forecast in the terminal
./kasblik dashboard            # http://localhost:8770, Ctrl+C stops it
./kasblik import FILE.csv      # older bank history or credit card transactions
./kasblik bank-codes           # payment types your banks send, for a bank report
```

The commands do the same as the setup page and the dashboard. After logging in at the bank
you land on a page that doesn't load; copy its full address into `finish`. Starting the dashboard syncs first when the last sync is more than 12 hours
old. Banks allow about 4 automatic fetches per account per day.

**Older history.** Once your bank login is older than 90 days, many banks only share the
last 90 days over PSD2. For older years, import your bank's CSV download from the dashboard's
Imports & connections or with `import`; the format is recognised from its column names. Only
days before the connection's first transaction are added, so importing again is safe.
Credit card transaction downloads import the same way. Supported formats:

| Format | Where to download |
|---|---|
| ING account history | Mijn ING: Service, "Af- en bijschrijvingen downloaden", the account, the earliest "Van datum", comma-separated CSV (English column names) |
| ING credit card | Mijn ING: the credit card, download transactions (semicolon CSV, English column names) |
| Rabobank savings account | Rabobank website: download the savings account's transactions as CSV, from the earliest date |
| Rabobank credit card | Rabobank website: the credit card, download transactions as CSV |

A Rabobank savings account isn't in the bank connection, so its import adds the account itself.
It counts as cash, transfers to and from it don't count as spending or income, and its balance
follows the transfers your connected accounts show until the next import adds the interest.

`./kasblik --help` lists every command and rule.

## Files

| What | Where |
|---|---|
| Config and keys | `~/.config/kasblik/config.json`, `*.pem` |
| Budget, forecast settings | `~/.config/kasblik/budget.json`, `settings.json` |
| One-time purchases, repeating payments | `~/.config/kasblik/one_time.json`, `repeating.json` |
| Planned purchases | `~/.config/kasblik/planned.json` |
| Database, last sync | `~/.local/share/kasblik/finance.db`, `last_sync` |
| Code | `src/kasblik/` (Python package; `kasblik` in the root only starts it) |
| Dashboard | `src/kasblik/dashboard/` (plain HTML, CSS and web components; Chart.js in `vendor/`) |

View choices like the date range, table views, tabs and the what-if slider are kept in the
browser. Only the code belongs in git; `.gitignore` keeps keys, databases and the demo out.

**Backup.** Back up `~/.config/kasblik/` and `~/.local/share/kasblik/` to
your own storage, encrypted if it leaves the house. History older than the bank still
returns, the budget and the key can't be fetched again. Don't put them in a git hosting
service, not even a private repository.

## With an AI agent

An AI agent can install and run Kasblik for you and answer questions about your money: the
command line gives JSON (`kasblik forecast --json`, `kasblik timeline ...`) and `kasblik mcp`
runs an MCP server with the same data, plus syncing and budget changes after you agree, and
labelling what you spend with categories.
[docs/agents.md](https://github.com/NealimeKenna/kasblik/blob/main/docs/agents.md) explains the setup, what only you should do (bank logins,
keys) and the privacy trade-off: what the agent reads goes to its AI provider. Agents that work
on the code itself read [AGENTS.md](https://github.com/NealimeKenna/kasblik/blob/main/AGENTS.md).

## Limitations

- **Personal use only.** Enable Banking's free tier and Tiingo's free plan are for your own
  use; Tiingo's terms also forbid showing its data to others.
- **Bank access expires.** PSD2 consent lasts up to 180 days. The dashboard warns 14 days
  before it ends, with a Reconnect button (or `kasblik connect BANK`). Reconnecting keeps
  your history and settings.
- **One currency.** All accounts are added up in your country's currency, without
  converting. Investment values assume a euro account.
- **Categories only through an agent.** ING and Revolut don't send merchant categories. A
  connected AI agent can label the businesses and people you pay, and the
  overview page uses the labels; the main dashboard and the forecast don't.
- **Tiingo allows 50 requests an hour.** The first price download for a large portfolio takes
  more than one sync; each sync says how many stocks are left.
- **The forecast extrapolates the past.** One-offs swing 25 to 45% from year to year, and a
  short investment history in a rising market gives a high growth rate. Treat it as a
  direction, not a promise, and nothing in it is financial advice.

## Development

Contributions are welcome, especially reports on how Kasblik works with your bank. See
[CONTRIBUTING.md](https://github.com/NealimeKenna/kasblik/blob/main/CONTRIBUTING.md); security problems go privately, see [SECURITY.md](https://github.com/NealimeKenna/kasblik/blob/main/SECURITY.md).

Tests run on the demo household and small made-up cases, never on your own data:

```sh
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
node --test "tests/*.test.mjs"     # dashboard amount parsing, Node 22 or newer
```

GitHub Actions runs them on every push, on Linux, macOS and Windows.

**Adding a bank's CSV format.** One file in `src/kasblik/importers/`, like `ing.py`: a
function that turns the CSV rows into transactions (date, amount in cents, currency,
counterparty, description, the account's IBAN for history, and the original row), and an
`Importer` entry with the format's name, its column names (that's how a file is recognised),
the delimiter and where to download it. `add_history` and `add_card_transactions` in
`common.py` do the rest. Add it to `IMPORTERS` in `importers/__init__.py`, with a test.

**Bank quirks.** `src/kasblik/banks.py` lists the banks that are tested (others show as
beta) and per-bank description noise to cut off; `payment_kinds.py` maps payment type codes
and wording to card, cash, direct debit or transfer.

## License

[PolyForm Noncommercial 1.0.0](https://github.com/NealimeKenna/kasblik/blob/main/LICENSE). Free to use, change and share for noncommercial
purposes; it may not be sold.
