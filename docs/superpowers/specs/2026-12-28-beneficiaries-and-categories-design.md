# Beneficiaries and categories through the MCP

Status: approved on 2026-12-28

## Why

Kasblik only knows the text a bank sends with a payment. The user wants a connected agent to
turn that into known beneficiaries with a readable name and one or more categories. Labelling
a beneficiary once covers all its payments, past and future.

## Goals

- An agent can work through the payees that aren't known yet, in small batches.
- A beneficiary can have several names and several accounts.
- The user's categories stay a tidy list, each with a short name and a description.

## Not included

- Category totals, dashboard changes and command line commands. With several categories on one
  beneficiary, totals first need a rule against counting a payment twice.
- Any effect on the forecast or the budget. Their numbers stay the same.
- Deleting beneficiaries or categories, renaming categories, and labels on single payments.

## Approaches for finding a payment's beneficiary

1. **Look it up when reading, on exact name or account (chosen).** Sync and the importers stay
   as they are, and a new link covers old payments immediately. Each spelling has to be added.
2. **Patterns only.** Fewer entries, but a broad pattern silently claims the wrong payments.
   The user wants patterns as an exception on top of approach 1, never as the starting point.
3. **Store the beneficiary on each payment.** Allows exceptions per payment, but sync rewrites
   recent payments and would wipe the link.

## Tables

| Table | Columns |
|---|---|
| `categories` | `name` (the key, capitals ignored), `description` |
| `beneficiaries` | `id`, `name` (the readable name) |
| `beneficiary_identifiers` | `kind` (`name`, `account` or `pattern`), `value`, `beneficiary_id`; `kind` and `value` together are the key |
| `beneficiary_categories` | `beneficiary_id`, `category_name`; together the key |

An identifier therefore belongs to one beneficiary. Existing databases get the tables the next
time Kasblik opens them.

## Matching

- The first match counts: exact name, then pattern, then account. Names go before accounts
  because payment processors use one account for many shops.
- Capitals and extra spaces are ignored. Spaces in account numbers are too.
- `unknown` stands for a missing name. It is never matched as a name and can't be a bank name.
- In a pattern, `*` stands for any text and everything else is literal. Patterns only apply to
  names. If several match, the one with the most literal characters wins.
- A new beneficiary can't have patterns. They can only be added with an update, and only if
  the pattern has at least three letters or digits and covers at least two payee names already in
  the data. The reply lists those names, so the agent can see what it claimed.

## Tools

| Tool | What it does |
|---|---|
| `list_categories` | All categories with description and number of beneficiaries |
| `create_categories` | Adds a list of categories, each with `name` (at most 30 characters) and `description` |
| `list_uncategorized_expenditures` | Payees without a known beneficiary; `limit` is 10 by default, 100 at most |
| `import_beneficiaries` | Adds a list, each with `name`, `bank_names`, `accounts` and `categories` |
| `search_beneficiaries` | Finds text in readable names, bank names, patterns and, for text with a digit, accounts; returns everything known, with ids |
| `update_beneficiaries` | Changes a list by `id`: `name`, `bank_names`, `accounts`, `patterns`, `categories` |

- The server instructions, and the descriptions of the import and update tools, tell the agent to
  call `list_categories` at least once before it starts labelling. The descriptions also say to
  use exact names first, and a pattern only when a payee's name keeps changing.
- Import and update refuse unknown categories and point to `list_categories` and
  `create_categories`. A beneficiary always keeps at least one category and one identifier.
- Every beneficiary in an import, update or search reply has `account_matches`: per linked
  account, the other payee names it claims only because of that account.
- In an update, a list that is given replaces the old one and anything left out stays the same.
- A call saves everything or nothing. An error names the entry that caused it, and for an
  identifier already in use, the beneficiary that has it.
- Import refuses a readable name that already exists and gives its id, so a new spelling is added
  to the existing beneficiary instead of making a second one.
- The agent doesn't have to confirm each batch with the user, because nothing else in Kasblik
  depends on these labels.

## The uncategorized list

- One row per payee name: number of payments, total, first and last date, up to three different
  descriptions, and its accounts. Each account shows how many other payee names use it, so a
  payment processor stands out.
- Payees with the most payments come first. The reply also says how many payees remain.
- It covers money going out, including purchases on imported credit cards. Transfers to the
  user's own accounts, the joint account's holders (exact names) and Trading 212 are left out.
- Payments without a name or description can only be linked by account. Those that aren't are
  counted, not listed.

## Where it goes

- A new module `beneficiaries.py` holds matching, listing, importing, searching and updating.
  `mcp_server.py` gets the tool entries and `database.py` the tables.
- `load_cash_flows` also returns the other party's account. That must not show up in the output
  of existing tools or the dashboard.
- `README.md` ("No categories" under Limitations), `docs/agents.md` and the map in `AGENTS.md`
  are updated.

## Testing

- Tests come first and use made-up data: match order, several names and accounts, patterns and
  their limits, refused duplicates and unknown categories, saving everything or nothing, the
  list's limit and exclusions, and opening an older database.
- The forecast and timelines on the demo household are identical before and after.
- One full round through the MCP server on the demo household: list, create, import, list again.
