import json
import os
import sqlite3
import subprocess
import sys

import pytest

from conftest import PROJECT, TEST_HOME
from kasblik import config
from kasblik.mcp_server import INSTRUCTIONS, TOOLS, call_tool


def run_kasblik(*arguments, stdin=None):
    environment = {**os.environ, "KASBLIK_HOME": TEST_HOME, "PYTHONPATH": str(PROJECT / "src")}
    return subprocess.run([sys.executable, "-m", "kasblik", *arguments], input=stdin, capture_output=True, text=True, env=environment, timeout=60)


def test_cli_json_matches_the_forecast(demo):
    forecast = json.loads(run_kasblik("forecast", "3", "--json").stdout)
    accounts = json.loads(run_kasblik("accounts", "--json").stdout)
    assert len(forecast["projection"]) == 3
    assert {account["bank"] for account in accounts} == {"Demo Bank", "Trading 212"}
    assert forecast["balance"] == sum(account["balance"] for account in accounts if account["source"] == "enable_banking")


def test_cli_timeline_what_if_and_budget_line(demo):
    rows = json.loads(run_kasblik("timeline", "2026-01-01", "2026-03-31", "month").stdout)
    what_if = json.loads(run_kasblik("what-if", "20000").stdout)
    rent = json.loads(run_kasblik("budget-line", "2").stdout)
    assert [row["start"] for row in rows] == ["2026-01-01", "2026-02-01", "2026-03-01"]
    assert what_if["monthly_deposit"] == 20000
    assert rent["line"]["name"] == "Rent"


def test_cli_refuses_bad_input_with_a_message(demo):
    result = run_kasblik("timeline", "2026-03-01", "2026-01-01")
    assert (result.returncode, result.stderr.strip()) == (1, "kasblik: use from <= to, at most 7320 days, granularity one of day, week, month")


def test_mcp_session(demo):
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_overview", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_budget_line", "arguments": {"index": 99}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}},
        {"jsonrpc": "2.0", "id": 6, "method": "no/such/method"},
    ]
    result = run_kasblik("mcp", stdin="".join(json.dumps(message) + "\n" for message in messages) + "not json\n")
    replies = [json.loads(line) for line in result.stdout.splitlines()]
    assert [reply["id"] for reply in replies] == [1, 2, 3, 4, 5, 6, None]
    assert replies[0]["result"]["protocolVersion"] == "2025-06-18"
    assert "update_budget" in [tool["name"] for tool in replies[1]["result"]["tools"]]
    overview = json.loads(replies[2]["result"]["content"][0]["text"])
    assert overview["region"]["currency"] == "EUR" and overview["bank_balance"] > 0
    assert replies[3]["result"]["isError"] is True
    assert [replies[4]["error"]["code"], replies[5]["error"]["code"], replies[6]["error"]["code"]] == [-32602, -32601, -32700]


def test_mcp_update_budget_validates_and_saves(demo, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "BUDGET", str(tmp_path / "budget.json"))
    line = {"name": "Childcare", "cents": -60000, "match": ["kinderopvang"], "from": "2027-03", "until": None, "by_card": False}
    refused = call_tool("update_budget", {"budget": {"start_month": "2027-13", "lines": [line]}})
    saved = call_tool("update_budget", {"budget": {"start_month": "2026-12", "lines": [line]}})
    assert refused["isError"] is True
    budget = json.loads(saved["content"][0]["text"])
    assert (budget["start_month"], [(line["name"], line["from"]) for line in budget["lines"]]) == ("2026-12", [("Childcare", "2027-03")])


def test_mcp_update_planned_validates_and_saves(demo, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PLANNED", str(tmp_path / "planned.json"))
    kitchen = {"name": "Kitchen", "cents": -1200000, "month": "2099-03", "until": "2099-05", "match": ["keukenzaak"]}
    refused = call_tool("update_planned", {"planned": [{**kitchen, "until": "2099-01"}]})
    saved = call_tool("update_planned", {"planned": [kitchen]})
    assert refused["isError"] is True
    [purchase] = json.loads(saved["content"][0]["text"])["planned"]
    assert (purchase["name"], purchase["remaining"], purchase["status"]) == ("Kitchen", -1200000, "planned")


@pytest.mark.parametrize("arguments", [{"monthly_deposit": -1}, {}])
def test_mcp_tool_errors_are_reported_not_raised(demo, arguments):
    assert call_tool("try_monthly_deposit", arguments)["isError"] is True


def tool_result(name, arguments):
    result = call_tool(name, arguments)
    assert result["isError"] is False, result["content"][0]["text"]
    return json.loads(result["content"][0]["text"])


def test_mcp_categorizes_an_expenditure(demo):
    payee = tool_result("list_uncategorized_expenditures", {"limit": 1})["payees"][0]
    tool_result("create_categories", {"categories": [{"name": "Demo groceries", "description": "Made-up shops"}]})
    assert "Demo groceries" in [category["name"] for category in tool_result("list_categories", {})["categories"]]
    [imported] = tool_result(
        "import_beneficiaries", {"beneficiaries": [{"name": "Demo shop", "bank_names": [payee["name"]], "categories": ["Demo groceries"]}]}
    )["beneficiaries"]
    [renamed] = tool_result("update_beneficiaries", {"beneficiaries": [{"id": imported["id"], "name": "Demo supermarket"}]})["beneficiaries"]
    assert renamed["name"] == "Demo supermarket"
    assert [found["id"] for found in tool_result("search_beneficiaries", {"text": payee["name"]})["beneficiaries"]] == [imported["id"]]
    assert payee["name"] not in [other["name"] for other in tool_result("list_uncategorized_expenditures", {"limit": 100})["payees"]]


def test_mcp_tells_the_agent_to_list_categories_first():
    assert "list_categories" in INSTRUCTIONS
    for name in ("import_beneficiaries", "update_beneficiaries"):
        assert "list_categories" in TOOLS[name][0]


def test_mcp_reports_a_locked_database(demo, monkeypatch):
    def locked(database, arguments):
        raise sqlite3.OperationalError("database is locked")

    description, schema, _ = TOOLS["list_categories"]
    monkeypatch.setitem(TOOLS, "list_categories", (description, schema, locked))
    result = call_tool("list_categories", {})
    assert (result["isError"], result["content"][0]["text"]) == (True, "database is locked")


def test_mcp_labels_part_of_a_payee_by_description(demo):
    tool_result("create_categories", {"categories": [{"name": "Demo music", "description": "Made-up streaming"}]})
    rule = {"bank_name": "Spotify", "description": "*demo*"}
    [music] = tool_result("import_beneficiaries", {"beneficiaries": [{"name": "Demo music", "description_rules": [rule], "categories": ["Demo music"]}]})[
        "beneficiaries"
    ]
    assert music["rule_matches"][0]["payments"] > 0
    assert "Spotify" not in [payee["name"] for payee in tool_result("list_uncategorized_expenditures", {"limit": 100})["payees"]]


def test_mcp_explains_description_rules():
    for name in ("import_beneficiaries", "update_beneficiaries"):
        description, schema, _ = TOOLS[name]
        rules = schema["properties"]["beneficiaries"]["items"]["properties"]["description_rules"]
        assert rules["items"]["required"] == ["bank_name", "description"]
        assert "rule_matches" in description
    assert "description_rules" in TOOLS["list_uncategorized_expenditures"][0]


def test_mcp_tells_the_agent_to_unlink_a_payment_company():
    assert "remove its name from bank_names" in TOOLS["update_beneficiaries"][0]
