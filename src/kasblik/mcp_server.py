import contextlib
import io
import json
import sqlite3
import sys
from datetime import date
from importlib.metadata import version

from kasblik import beneficiaries
from kasblik.bank_report import bank_codes_report
from kasblik.config import load_config, save_budget, save_planned
from kasblik.database import open_database
from kasblik.forecast import budget_line_details, build_forecast, what_if
from kasblik.queries import accounts_overview, checked_deposit, timeline
from kasblik.region import region
from kasblik.sync import sync

PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
INSTRUCTIONS = (
    "Kasblik holds the user's own bank and investment data and forecasts it. All amounts are integer cents in the "
    "currency from get_overview's region; negative means money going out. Dates are ISO (YYYY-MM-DD), months YYYY-MM. "
    "This is private financial data: don't share it beyond answering the user. Ask the user before calling sync "
    "(banks allow about 4 fetches a day), update_budget or update_planned. "
    "To categorize spending, call list_categories at least once before labelling anything, then work through "
    "list_uncategorized_expenditures. Categories and beneficiaries don't change the forecast or the budget."
)
MONTHS_SCHEMA = {"type": "integer", "minimum": 1, "maximum": 120, "description": "Months ahead, default 6"}
TEXT_SCHEMA = {"type": "string"}
TEXT_LIST_SCHEMA = {"type": "array", "items": TEXT_SCHEMA}
DESCRIPTION_RULE_SCHEMA = {
    "type": "object",
    "properties": {"bank_name": TEXT_SCHEMA, "description": TEXT_SCHEMA},
    "required": ["bank_name", "description"],
    "additionalProperties": False,
}
BENEFICIARY_PROPERTIES = {
    "name": TEXT_SCHEMA,
    "bank_names": TEXT_LIST_SCHEMA,
    "accounts": TEXT_LIST_SCHEMA,
    "description_rules": {"type": "array", "items": DESCRIPTION_RULE_SCHEMA},
    "categories": TEXT_LIST_SCHEMA,
}


def get_overview(database, arguments):
    forecast = build_forecast(database, 1)
    return {
        "region": region(load_config(), database),
        "last_synced": database.execute("SELECT MAX(date) FROM balances").fetchone()[0],
        "accounts": accounts_overview(database),
        "bank_balance": forecast["balance"],
        "investments": forecast["investments"] if forecast["has_investments"] else None,
        "average_month_next_12": forecast["average_gain"],
    }


def get_forecast(database, arguments):
    return build_forecast(database, int(arguments.get("months", 6)))


def get_timeline(database, arguments):
    deposit = arguments.get("monthly_deposit")
    return timeline(
        database,
        date.fromisoformat(arguments["from"]),
        date.fromisoformat(arguments["to"]),
        arguments.get("granularity", "month"),
        None if deposit is None else checked_deposit(int(deposit)),
    )


def get_budget(database, arguments):
    return build_forecast(database, 1)["budget"]


def get_budget_line(database, arguments):
    return budget_line_details(database, int(arguments["index"]))


def try_monthly_deposit(database, arguments):
    return what_if(database, checked_deposit(int(arguments["monthly_deposit"])))


def get_bank_codes(database, arguments):
    return {"report": bank_codes_report(database)}


def run_sync(database, arguments):
    sync(load_config(), database)
    return {"synced": True}


def update_budget(database, arguments):
    save_budget(arguments["budget"])
    return build_forecast(database, 1)["budget"]


def get_planned(database, arguments):
    return {"planned": build_forecast(database, 1)["planned"]}


def update_planned(database, arguments):
    save_planned(arguments["planned"])
    return get_planned(database, arguments)


def list_categories(database, arguments):
    return {"categories": beneficiaries.list_categories(database)}


def create_categories(database, arguments):
    return {"categories": beneficiaries.create_categories(database, arguments["categories"])}


def list_uncategorized_expenditures(database, arguments):
    return beneficiaries.uncategorized_expenditures(database, arguments.get("limit", 10))


def import_beneficiaries(database, arguments):
    return {"beneficiaries": beneficiaries.import_beneficiaries(database, arguments["beneficiaries"])}


def search_beneficiaries(database, arguments):
    return {"beneficiaries": beneficiaries.search_beneficiaries(database, arguments["text"])}


def update_beneficiaries(database, arguments):
    return {"beneficiaries": beneficiaries.update_beneficiaries(database, arguments["beneficiaries"])}


def entries_schema(argument, properties, required):
    entry = {"type": "object", "properties": properties, "required": required, "additionalProperties": False}
    return {"type": "object", "properties": {argument: {"type": "array", "items": entry}}, "required": [argument]}


TOOLS = {
    "get_overview": (
        "Accounts with their balances, the bank and investment totals, the average month over the next 12 months, the region and when it last synced. Start here.",
        {"type": "object", "properties": {}},
        get_overview,
    ),
    "get_forecast": (
        "The full forecast: recurring payments, budget with actuals, one-off allowance, extra pay, investments, monthly projection and past 12 months.",
        {"type": "object", "properties": {"months": MONTHS_SCHEMA}},
        get_forecast,
    ),
    "get_timeline": (
        "Money in and out, balance, investment value and dividends per day, week or month between two dates, actual for the past and forecast for the future.",
        {
            "type": "object",
            "properties": {
                "from": {"type": "string", "description": "First date, YYYY-MM-DD"},
                "to": {"type": "string", "description": "Last date, YYYY-MM-DD"},
                "granularity": {"type": "string", "enum": ["day", "week", "month"]},
                "monthly_deposit": {"type": "integer", "description": "Optional investment deposit per month in cents, instead of the current one"},
            },
            "required": ["from", "to"],
        },
        get_timeline,
    ),
    "get_budget": (
        "The budget lines with their amounts, match words, start and end months, recent averages and what the forecast uses.",
        {"type": "object", "properties": {}},
        get_budget,
    ),
    "get_budget_line": (
        "One budget line by its index: monthly amounts over the last year and the transactions it matched.",
        {"type": "object", "properties": {"index": {"type": "integer", "minimum": 0}}, "required": ["index"]},
        get_budget_line,
    ),
    "get_planned": (
        "Planned purchases (large one-offs the user expects, like a renovation) with what is already paid, what the forecast still counts and their status.",
        {"type": "object", "properties": {}},
        get_planned,
    ),
    "try_monthly_deposit": (
        "What a different monthly investment deposit (in cents) does to bank balance, investments and net worth after 1, 5 and 10 years. The forecast's math, not advice.",
        {"type": "object", "properties": {"monthly_deposit": {"type": "integer", "minimum": 0}}, "required": ["monthly_deposit"]},
        try_monthly_deposit,
    ),
    "get_bank_codes": (
        "The payment types each bank sends and how Kasblik classifies them, without amounts or names. Useful when card payments or transfers are classified wrong.",
        {"type": "object", "properties": {}},
        get_bank_codes,
    ),
    "sync": (
        "Fetch new transactions and balances from the banks and investment platform. Ask the user first: banks allow about 4 fetches per account per day.",
        {"type": "object", "properties": {}},
        run_sync,
    ),
    "update_budget": (
        "Replace the whole budget. Read it with get_budget first, change only what the user asked for, and confirm with the user before calling. "
        "Lines: name, cents (negative for costs), match (words), from and until (YYYY-MM or null), by_card.",
        {
            "type": "object",
            "properties": {
                "budget": {
                    "type": "object",
                    "properties": {
                        "start_month": {"type": ["string", "null"]},
                        "lines": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "name": {"type": "string"},
                                    "cents": {"type": "integer"},
                                    "match": {"type": "array", "items": {"type": "string"}},
                                    "from": {"type": ["string", "null"]},
                                    "until": {"type": ["string", "null"]},
                                    "by_card": {"type": "boolean"},
                                },
                                "required": ["name", "cents", "match"],
                            },
                        },
                    },
                    "required": ["start_month", "lines"],
                }
            },
            "required": ["budget"],
        },
        update_budget,
    ),
    "update_planned": (
        "Replace all planned purchases. Read them with get_planned first, change only what the user asked for, and confirm with the user before calling. "
        "Each: name, cents (negative for spending), month (YYYY-MM), until (YYYY-MM to spread it evenly up to that month, or null), match (words that "
        "find its payments), added (YYYY-MM-DD, payments before it don't count; keep it), is_paid (true once the user says it's paid).",
        {
            "type": "object",
            "properties": {
                "planned": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "cents": {"type": "integer"},
                            "month": {"type": "string"},
                            "until": {"type": ["string", "null"]},
                            "match": {"type": "array", "items": {"type": "string"}},
                            "added": {"type": "string"},
                            "is_paid": {"type": "boolean"},
                        },
                        "required": ["name", "cents", "month"],
                    },
                }
            },
            "required": ["planned"],
        },
        update_planned,
    ),
    "list_categories": (
        "The user's spending categories with their descriptions and how many beneficiaries each has. Call this at least once before you start labelling.",
        {"type": "object", "properties": {}},
        list_categories,
    ),
    "create_categories": (
        f"Add categories, each with a unique short name (at most {beneficiaries.CATEGORY_NAME_MAX_LENGTH} characters) and a description of what belongs in it. "
        "Call list_categories first and reuse a category that fits.",
        entries_schema("categories", {"name": TEXT_SCHEMA, "description": TEXT_SCHEMA}, ["name", "description"]),
        create_categories,
    ),
    "list_uncategorized_expenditures": (
        "Spending whose payee isn't linked to a known beneficiary, one row per payee, most payments first. "
        "An account with other_payee_names above 0 is shared, often by a payment processor: don't link it. "
        "A 0 doesn't prove that it isn't shared. If the payee is a payment or ticket company and the descriptions name the real shop, "
        "use description_rules instead of linking the payee's name.",
        {
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": beneficiaries.UNCATEGORIZED_MAX_LIMIT, "description": "Payees to return, default 10"}},
        },
        list_uncategorized_expenditures,
    ),
    "import_beneficiaries": (
        "Add new beneficiaries: name (natural and readable), categories (at least one), and bank_names (exactly as listed), accounts, description_rules or a mix. "
        "Prefer bank_names; add an account only when it clearly belongs to this payee, and check account_matches in the reply for other payees it claims. "
        "A description rule links only the payments to one bank_name whose whole description matches, where * stands for any text, such as *photo shop*; "
        "use it when the payee is a payment company. It must match a payment already in the data; check rule_matches in the reply. "
        "Call list_categories at least once before labelling, and search_beneficiaries to see if the beneficiary is already known. "
        "Saves everything or nothing.",
        entries_schema("beneficiaries", BENEFICIARY_PROPERTIES, ["name", "categories"]),
        import_beneficiaries,
    ),
    "search_beneficiaries": (
        "Find known beneficiaries by part of their name, bank names, patterns, description rules or account number. Gives the ids that update_beneficiaries needs.",
        {"type": "object", "properties": {"text": TEXT_SCHEMA}, "required": ["text"]},
        search_beneficiaries,
    ),
    "update_beneficiaries": (
        "Change beneficiaries by id. A list you give replaces the old one, so include what should stay; fields you leave out don't change. "
        "Call list_categories at least once before labelling. Link exact bank_names first; only when a payee's name keeps changing, "
        "add a pattern, where * stands for any text. A new pattern needs at least 3 letters or digits and must cover at least 2 payee names "
        "already in the data. Use description_rules when one payee name covers several shops; they go before bank_names. "
        "If the payee is a payment company, also remove its name from bank_names; otherwise every other purchase through it keeps this label. "
        "Check rule_matches, pattern_matches and account_matches in the reply. Saves everything or nothing.",
        entries_schema("beneficiaries", {"id": {"type": "integer"}, **BENEFICIARY_PROPERTIES, "patterns": TEXT_LIST_SCHEMA}, ["id"]),
        update_beneficiaries,
    ),
}


def call_tool(name, arguments):
    handler = TOOLS[name][2]
    with contextlib.redirect_stdout(io.StringIO()) as log:
        try:
            data = handler(open_database(), arguments)
        except (KeyError, TypeError, ValueError, SystemExit, sqlite3.Error) as error:
            return {"content": [{"type": "text", "text": f"{error} {log.getvalue()}".strip()}], "isError": True}
    result = {**data, "log": log.getvalue().splitlines()} if log.getvalue() and isinstance(data, dict) else data
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, default=str)}], "isError": False}


def respond(message):
    method, params = message.get("method"), message.get("params") or {}
    match method:
        case "initialize":
            requested = params.get("protocolVersion")
            return {
                "protocolVersion": requested if requested in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "kasblik", "version": version("kasblik")},
                "instructions": INSTRUCTIONS,
            }
        case "ping":
            return {}
        case "tools/list":
            return {"tools": [{"name": name, "description": description, "inputSchema": schema} for name, (description, schema, _) in TOOLS.items()]}
        case "tools/call" if params.get("name") in TOOLS:
            return call_tool(params["name"], params.get("arguments") or {})
        case "tools/call":
            raise LookupError(f"unknown tool {params.get('name')!r}")
        case _:
            raise NotImplementedError(f"unknown method {method!r}")


def serve():
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not valid JSON"}}
        else:
            if "id" not in message:
                continue
            try:
                reply = {"jsonrpc": "2.0", "id": message["id"], "result": respond(message)}
            except NotImplementedError as error:
                reply = {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32601, "message": str(error)}}
            except LookupError as error:
                reply = {"jsonrpc": "2.0", "id": message["id"], "error": {"code": -32602, "message": str(error)}}
        sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
        sys.stdout.flush()
