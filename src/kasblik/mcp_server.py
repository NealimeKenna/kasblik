import contextlib
import io
import json
import sys
from datetime import date
from importlib.metadata import version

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
    "(banks allow about 4 fetches a day), update_budget or update_planned."
)
MONTHS_SCHEMA = {"type": "integer", "minimum": 1, "maximum": 120, "description": "Months ahead, default 6"}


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
}


def call_tool(name, arguments):
    handler = TOOLS[name][2]
    with contextlib.redirect_stdout(io.StringIO()) as log:
        try:
            data = handler(open_database(), arguments)
        except (KeyError, TypeError, ValueError, SystemExit) as error:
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
