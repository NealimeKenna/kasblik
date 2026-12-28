# Kasblik: notes for coding agents

Kasblik is a personal finance dashboard that runs on the user's own machine: it reads bank
accounts (PSD2 via Enable Banking) and investments (Trading 212), stores everything locally
in SQLite and forecasts balance and net worth. Python package in `src/kasblik`, dashboard
in plain HTML/CSS/JS in `src/kasblik/dashboard`. Human docs: `README.md`,
`CONTRIBUTING.md`. Helping someone *use* Kasblik rather than develop it: `docs/agents.md`.

## Ground rules

- **Real financial data stays private.** The user's data lives in `~/.config/kasblik` and
  `~/.local/share/kasblik`. Never print or read key material (`*.pem`, API keys and secrets
  in `config.json`), and never put real amounts, names, account numbers or transactions in
  commits, tests, issues, screenshots or chat output beyond what the user asked for.
- **Develop on demo data.** `demo/make-demo-data FOLDER` builds a made-up household; point
  Kasblik at it with `KASBLIK_HOME=FOLDER`. Tests use their own temporary folder.
- **Don't act on real accounts unprompted.** No `sync`, bank login or reconnect unless the user
  asks: banks allow about 4 fetches per account per day, and consent is theirs. Don't edit
  their budget or settings files without asking.
- **Ports:** the user's own dashboard runs on 8770. Run test dashboards on 8771 or higher and
  stop them when done.
- **Commits:** check new commits and messages for personal details before pushing. Keep code
  and texts generic; bank- and country-specific things live in their own modules.

## Commands

```sh
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest                      # all Python tests, about 3 seconds
node --test "tests/*.test.mjs"                  # dashboard amount parsing (Node 22+)
demo/make-demo-data /tmp/kasblik-demo           # made-up household
KASBLIK_HOME=/tmp/kasblik-demo ./kasblik dashboard 8771
KASBLIK_HOME=/tmp/kasblik-demo ./kasblik forecast 6 --json
./kasblik --help                                # every command and forecast rule
```

`./kasblik` in the repo root starts the installed package from `.venv`. Python changes need a
dashboard restart; static dashboard files don't.

## Map

| Where | What |
|---|---|
| `cli.py`, `server.py` | Command line and the local dashboard server (localhost only, Host and Origin checked) |
| `mcp_server.py`, `queries.py` | MCP server and the shared JSON-facing queries used by CLI, server and MCP |
| `config.py`, `database.py`, `region.py` | Config files, SQLite schema, country/locale/currency |
| `enable_banking.py`, `sync.py`, `banks.py` | Bank connection and sync, per-bank quirks and the tested-bank list |
| `importers/` | CSV importers: one `Importer` entry per format, shared logic in `common.py` |
| `payment_kinds.py`, `cash_flows.py` | Payment kind per bank code or wording; cash flows without own transfers |
| `recurring.py`, `one_offs.py`, `extra_pay.py` | Detection rules |
| `beneficiaries.py` | Spending categories and beneficiaries, labelled by an agent; not used by the forecast |
| `model.py`, `events.py`, `timeline.py`, `forecast.py` | Forecast model, future events, per-period rows, dashboard data |
| `investments/` | Trading 212, prices (Tiingo, ECB), returns |
| `overview.py`, `dashboard/overview/` | The overview page: its own calculations, `/api/overview` and page, separate from the forecast |
| `bank_report.py` | `kasblik bank-codes`: payment types without personal data |
| `dashboard/` | `app.js`, web components in `components/`, formatting in `lib/format.js` |

## Conventions

Full list in `CONTRIBUTING.md`. In short: standard library first; no build step or framework
for the dashboard; names written out (no abbreviations or single letters); no code comments
(reasons go in names or the commit message); logic inline unless reused; no dead code; every
bug fix gets a test that fails without it; amounts are integer cents everywhere.

## Verifying a change

1. **Refactors keep the numbers.** Before changing structure, capture outputs on the demo
   household and, if the user agrees, on their own data read-only (`dashboard_data`,
   timelines for day/week/month, `what_if`). Afterwards they must be identical; explain every
   difference that is intended.
2. **Bug fixes** come with a test that fails before the fix. Check that it does.
3. **Run both test suites.** CI runs them on Linux, macOS and Windows.
4. **UI changes:** start a demo dashboard, look at it in a browser, check the console for
   errors, then stop the server.
5. **Before pushing:** scan the new commits for names, account numbers, amounts and home paths.

## Common tasks

- **A bank's payment types** are wrong: add its codes or wording to `payment_kinds.py`; ask the
  user for `kasblik bank-codes` output, never raw transactions.
- **A CSV format:** a new file in `importers/` with an `Importer` entry, added to `IMPORTERS`,
  plus a test with made-up rows.
- **A country:** `region.py` (locale, currency); extra-pay fallbacks in `extra_pay.py`.
- **An investment platform:** discuss first. Each platform gets its own dashboard blocks, with
  a combined investments total; the code still assumes Trading 212 in places.
