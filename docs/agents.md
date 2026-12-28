# Using Kasblik with an AI agent

Kasblik works well with an AI agent (Claude, Codex, Copilot, Gemini or any other) that helps
you install it, keep it running and answer questions about your money. This page is for you
and for the agent. Agents that change Kasblik's code should read [`AGENTS.md`](../AGENTS.md).

**Privacy first.** Whatever the agent reads goes to the company that runs its AI model:
balances, payments, payees and their account numbers. Only connect an agent you're
comfortable sharing that with, or one that runs locally. Kasblik itself sends nothing
anywhere.

## What the agent can do, and what stays with you

| The agent can | Only you do |
|---|---|
| Install Kasblik and its Python environment, start and stop the dashboard | Create the Enable Banking account and application, and download its key file |
| Walk you through the setup page and explain each step | Log in at your bank (passwords, codes, app approvals): never give these to an agent |
| Import CSV downloads you saved (`kasblik import FILE.csv`) | Create a Trading 212 API key in its app, and paste keys into the setup page yourself |
| Read your figures and answer questions about them | Decide on syncs and budget changes the agent proposes |
| Propose budget lines and planned purchases and, after you agree, save them | |
| Label who you pay with spending categories (MCP server) | |

Rules for the agent: never read or print key files (`~/.config/kasblik/*.pem`) or the API keys
in `~/.config/kasblik/config.json`; ask before syncing (banks allow about 4 fetches per account
per day); confirm budget and planned purchase changes with the user before saving; the forecast extrapolates the
past and is not financial advice.

## Installing

Python 3.11 or newer. From a copy of the repository:

```sh
./start                    # Linux: prepares everything, then opens the dashboard
uv tool install .          # or pipx install . : puts a "kasblik" command on the PATH
```

On macOS use `start.command`, on Windows `start.bat`. The dashboard runs on
http://localhost:8770. Its setup page asks for the country, the Enable Banking application,
the bank login, optional Trading 212 and Tiingo keys, and optional older history.

## Reading the data: JSON on the command line

These commands print JSON on stdout (`bank-codes` prints text). Amounts are integer cents in the user's currency (the
`region` in `get_overview`, or the country in the config); negative is money going out. Dates
are `YYYY-MM-DD`, months `YYYY-MM`.

| Command | What it gives |
|---|---|
| `kasblik accounts --json` | Accounts with balance, consent end and last transaction |
| `kasblik forecast [MONTHS] --json` | Everything the dashboard shows: recurring payments, budget with actuals, one-off allowance, extra pay, investments, projection, the past 12 months |
| `kasblik timeline FROM TO [day\|week\|month]` | Money in and out, balance, investment value and dividends per period, actual and forecast |
| `kasblik what-if CENTS` | A different monthly investment deposit, after 1, 5 and 10 years |
| `kasblik budget-line INDEX` | One budget line: monthly amounts and matched transactions |
| `kasblik bank-codes` | Payment types per bank, without amounts or names (text) |

Use `./kasblik` from the repository folder if it isn't installed as a command.

## MCP server

For agents that support the Model Context Protocol, `kasblik mcp` runs a server on stdin and
stdout. Register it with the command `kasblik` and the argument `mcp` (or the full path to
`./kasblik` in the repository). For example:

```json
{
  "mcpServers": {
    "kasblik": { "command": "kasblik", "args": ["mcp"] }
  }
}
```

```sh
claude mcp add kasblik -- kasblik mcp             # Claude Code
```

```toml
# Codex: ~/.codex/config.toml
[mcp_servers.kasblik]
command = "kasblik"
args = ["mcp"]
```

| Tool | What it does |
|---|---|
| `get_overview` | Accounts, bank and investment totals, the average month ahead, region, last sync. Start here |
| `get_forecast` | The full forecast, like `kasblik forecast --json` |
| `get_timeline` | Per-period rows between two dates, optionally with a different monthly deposit |
| `get_budget`, `get_budget_line` | Budget lines with their statistics; one line's details |
| `get_planned` | Planned purchases with what's paid, what the forecast still counts and their status |
| `try_monthly_deposit` | The what-if for a monthly investment deposit |
| `get_bank_codes` | Payment types per bank, for spotting misclassified payments |
| `sync` | Fetch new data from the banks and platform. Ask the user first |
| `update_budget` | Replace the budget, validated like the dashboard. Read it first, change only what was asked, confirm first |
| `update_planned` | Replace the planned purchases, same rules as `update_budget`; keep each purchase's `added` date |
| `list_categories`, `create_categories` | Your spending categories, each with a short name and a description; add new ones |
| `list_uncategorized_expenditures` | Payees without a known beneficiary, most payments first |
| `import_beneficiaries` | Add beneficiaries: a readable name, the names and accounts at the bank, rules on payee and description, categories |
| `search_beneficiaries` | Find known beneficiaries and their ids |
| `update_beneficiaries` | Change beneficiaries, add a pattern for a payee whose name keeps changing, or a rule on the description for a payment company |

## Answering questions well

- Start with `get_overview` (or `accounts --json` and `forecast --json`), check `last_synced`,
  and mention it when the data is old.
- "What do I spend on groceries?": find the budget line in `get_budget` and use
  `get_budget_line` for its months; without a line, look at the recent one-offs in the forecast.
- "Can I afford X?": use the projection and the lowest balance ahead, and say it's a forecast
  from past patterns, not a promise or advice.
- "Plan a new cost from next year": propose a budget line with `from` set to its first month,
  and save it with `update_budget` once the user agrees.
- "We're renovating, what does that do?": add the known purchases with `update_planned` once the
  user agrees (only the part paid from their own accounts), then show the projection and the
  lowest balance ahead. A purchase with status "not matched yet" needs the user to say whether
  it's paid or moved.
- A card payment shown as a subscription, or a transfer counted as spending: run
  `get_bank_codes` and help the user report it (see `CONTRIBUTING.md`), without real data.
- "Categorize my spending": call `list_categories` first, then work through
  `list_uncategorized_expenditures` a batch at a time. Reuse categories and beneficiaries that
  already exist. If a payment company hides the real shop, use a description rule instead of
  linking the company's name. No need to confirm each batch: the forecast and budget don't use
  the labels.
