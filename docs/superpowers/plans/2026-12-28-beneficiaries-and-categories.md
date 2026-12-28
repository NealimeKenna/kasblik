# Beneficiaries and Categories Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let an agent connected to the MCP server turn unknown payees into beneficiaries with a readable name and categories.

**Architecture:** Four new SQLite tables and one new module, `beneficiaries.py`, that validates, stores, searches and matches. Payments find their beneficiary when read, so sync, importers and stored transactions don't change. `mcp_server.py` exposes six tools as thin handlers.

**Tech Stack:** Python 3.11+, standard library `sqlite3` and `re`, pytest.

**Spec:** `docs/superpowers/specs/2026-12-28-beneficiaries-and-categories-design.md`

## Global Constraints

- Standard library only; no new dependencies. Must work on Linux, macOS and Windows.
- No code comments or docstrings. Names written out: no abbreviations, no single letters, also not in loops.
- Logic inline unless used more than once. No dead code.
- Amounts are integer cents, negative for money going out. Dates are ISO strings in output.
- Never run against the user's data: tests use the `database` and `demo` fixtures; manual runs set `KASBLIK_HOME` to a temporary folder. Never run `sync`. Only made-up names, accounts and amounts.
- Existing outputs (forecast, timeline, what-if, budget line, dashboard) stay identical.
- A write call saves everything or nothing. Bad input raises `ValueError` with a message naming the entry, such as `beneficiaries[1]: ...`.
- Commit messages: imperative summary, then the why if it isn't obvious, ending with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`. Don't push.
- Tests: `.venv/bin/python -m pytest`.

## Review Focus

- A string where a list belongs (`"bank_names": "SHOP"`) must be refused, not stored as single letters. Task 2.
- A misspelled or misplaced field (`names`, or `patterns` in an import) must be refused, not ignored. Tasks 2 and 4.
- Importing a known beneficiary again under a new spelling must point to the existing id, not make a second one. Task 2.
- A pattern such as `*` must not claim every payee; bank names with a literal `*` or `[` must work. Task 4.
- A locked database (dashboard syncing at the same time) must give a tool error, not end the MCP server. Task 5.

## Files

| File | Change |
|---|---|
| `src/kasblik/database.py` | Four tables in `SCHEMA` |
| `src/kasblik/beneficiaries.py` | New: everything about categories and beneficiaries |
| `src/kasblik/cash_flows.py` | Each cash flow gets `counterparty_account`; `UNKNOWN_PARTY` constant |
| `src/kasblik/model.py` | Household check becomes the function `is_household` |
| `src/kasblik/mcp_server.py` | Six tools, instructions, database errors |
| `tests/test_beneficiaries.py` | New: tests for Tasks 1 to 4 |
| `tests/test_agent_interfaces.py` | MCP tests |
| `README.md`, `docs/agents.md`, `AGENTS.md` | Docs |

---

### Task 1: Tables and categories

**Files:**
- Modify: `src/kasblik/database.py` (`SCHEMA`)
- Create: `src/kasblik/beneficiaries.py`
- Test: `tests/test_beneficiaries.py`

**Interfaces:**
- Produces: `create_categories(database, categories: list[dict]) -> list[dict]`, returning the full list after saving; `list_categories(database) -> list[dict]` with keys `name`, `description`, `beneficiaries` (a count), sorted by name ignoring capitals.
- Produces: `checked_text(value, label: str) -> str`, which returns the value with outer and repeated spaces removed, and raises `ValueError(f"{label} must be a non-empty text")` for a non-string or blank value.

Tables, added to `SCHEMA`:

```sql
CREATE TABLE IF NOT EXISTS categories (
    name TEXT PRIMARY KEY COLLATE NOCASE,
    description TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS beneficiaries (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS beneficiary_identifiers (
    kind TEXT NOT NULL CHECK (kind IN ('name', 'account', 'pattern')),
    value TEXT NOT NULL,
    beneficiary_id INTEGER NOT NULL REFERENCES beneficiaries(id),
    PRIMARY KEY (kind, value)
);
CREATE TABLE IF NOT EXISTS beneficiary_categories (
    beneficiary_id INTEGER NOT NULL REFERENCES beneficiaries(id),
    category_name TEXT NOT NULL COLLATE NOCASE REFERENCES categories(name),
    PRIMARY KEY (beneficiary_id, category_name)
);
```

- [ ] **Step 1: Write the failing tests**

```python
GROCERIES = {"name": "Groceries", "description": "Food and household supplies from supermarkets"}
TRANSPORT = {"name": "Transport", "description": "Public transport, fuel and parking"}


def test_categories_are_listed_by_name(database):
    create_categories(database, [TRANSPORT, GROCERIES])
    assert list_categories(database) == [{**GROCERIES, "beneficiaries": 0}, {**TRANSPORT, "beneficiaries": 0}]


@pytest.mark.parametrize(
    "refused",
    [
        {"name": "groceries", "description": "Again"},
        {"name": "  ", "description": "Blank"},
        {"name": "x" * 31, "description": "Too long"},
        {"name": "Travel"},
        {"name": "Travel", "description": "Trips", "colour": "red"},
        "Travel",
    ],
)
def test_a_refused_category_saves_none_of_the_batch(database, refused):
    create_categories(database, [GROCERIES])
    with pytest.raises(ValueError, match=r"categories\[1\]"):
        create_categories(database, [TRANSPORT, refused])
    assert [category["name"] for category in list_categories(database)] == ["Groceries"]


def test_category_names_ignore_capitals_beyond_ascii(database):
    create_categories(database, [{"name": "Énergie", "description": "Gas and power"}])
    with pytest.raises(ValueError, match="already exists"):
        create_categories(database, [{"name": "énergie", "description": "Again"}])


def test_an_older_database_gets_the_new_tables(tmp_path, monkeypatch):
    path = tmp_path / "older.db"
    with sqlite3.connect(path) as older:
        older.execute("CREATE TABLE accounts (id TEXT PRIMARY KEY, source TEXT NOT NULL, bank TEXT NOT NULL, name TEXT, iban TEXT, currency TEXT)")
        older.execute("INSERT INTO accounts VALUES ('main', 'enable_banking', 'Test Bank', 'J. Doe', NULL, 'EUR')")
    monkeypatch.setattr("kasblik.database.DATABASE", str(path))
    opened = open_database()
    assert list_categories(opened) == []
    assert opened.execute("SELECT name FROM accounts").fetchone()[0] == "J. Doe"
```

- [ ] **Step 2: Run them:** `.venv/bin/python -m pytest tests/test_beneficiaries.py -v`. Expected: collection fails, no module `kasblik.beneficiaries`.
- [ ] **Step 3: Implement** the tables, `CATEGORY_NAME_MAX_LENGTH = 30` and the three functions. Both fields are required and other fields are refused. Compare names with `.lower()` in Python, because `NOCASE` only covers ASCII. Write inside `with database:` so an error rolls the batch back. An empty or non-list `categories` raises `ValueError`.
- [ ] **Step 4: Run the full suite.** Expected: all pass.
- [ ] **Step 5: Commit** "Store categories with a short name and description".

---

### Task 2: Import, search and exact matching

**Files:**
- Modify: `src/kasblik/beneficiaries.py`
- Test: `tests/test_beneficiaries.py`

**Interfaces:**
- Consumes: `checked_text`, `create_categories`, `list_categories`.
- Produces: `import_beneficiaries(database, beneficiaries: list[dict]) -> list[dict]` and `search_beneficiaries(database, text: str) -> list[dict]`. Both return beneficiaries as `{"id", "name", "bank_names", "accounts", "patterns", "categories"}`, the last four as sorted lists; search sorts by name.
- Produces: `beneficiary_finder(database) -> Callable[[str, str | None], int | None]`: reads the identifiers once and returns `find(party, account)`.
- Produces: `normalized_name(name: str) -> str` (single spaces, lower case) and `normalized_account(account: str) -> str` (no spaces, upper case). Identifiers are stored normalized.

- [ ] **Step 1: Write the failing tests**

```python
MARKET = {"name": "Corner Market", "bank_names": ["CORNER MARKET 12", "Corner  Market 34"], "accounts": ["nl00 test 0000 0000 11"], "categories": ["groceries"]}


@pytest.fixture
def categorized(database):
    create_categories(database, [GROCERIES, TRANSPORT])
    return database


def test_import_keeps_several_names_and_accounts(categorized):
    [market] = import_beneficiaries(categorized, [MARKET])
    assert market == {
        "id": market["id"],
        "name": "Corner Market",
        "bank_names": ["corner market 12", "corner market 34"],
        "accounts": ["NL00TEST0000000011"],
        "patterns": [],
        "categories": ["Groceries"],
    }
    assert [category["beneficiaries"] for category in list_categories(categorized)] == [1, 0]


def test_names_are_matched_before_accounts(categorized):
    railway = {"name": "Railway", "bank_names": ["RAILWAY"], "categories": ["Transport"]}
    market, train = import_beneficiaries(categorized, [MARKET, railway])
    find = beneficiary_finder(categorized)
    assert find("corner market 34", None) == market["id"]
    assert find("Something else", "NL00TEST0000000011") == market["id"]
    assert find("Railway", "NL00TEST0000000011") == train["id"]
    assert find("Corner Market 99", None) is None


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"categories": ["Travel"]}, "create_categories"),
        ({"categories": []}, "category"),
        ({"bank_names": [], "accounts": []}, "bank name or account"),
        ({"bank_names": "KIOSK"}, "list"),
        ({"bank_names": [" "]}, "non-empty"),
        ({"names": ["KIOSK"]}, "names"),
        ({"patterns": ["KIOSK*"]}, "update_beneficiaries"),
        ({"bank_names": ["corner market 12"]}, "Corner Market"),
        ({"name": "corner market"}, "update_beneficiaries"),
    ],
)
def test_a_refused_beneficiary_saves_none_of_the_batch(categorized, changes, message):
    import_beneficiaries(categorized, [MARKET])
    railway = {"name": "Railway", "bank_names": ["RAILWAY"], "categories": ["Transport"]}
    kiosk = {"name": "Kiosk", "bank_names": ["KIOSK"], "categories": ["Groceries"], **changes}
    with pytest.raises(ValueError, match=r"beneficiaries\[1\]") as refusal:
        import_beneficiaries(categorized, [railway, kiosk])
    assert message in str(refusal.value)
    assert beneficiary_finder(categorized)("RAILWAY", None) is None


@pytest.mark.parametrize("text", ["corner", "MARKET 34", "TEST 0000", "test00000000"])
def test_search_finds_names_and_accounts(categorized, text):
    import_beneficiaries(categorized, [MARKET])
    assert [beneficiary["name"] for beneficiary in search_beneficiaries(categorized, text)] == ["Corner Market"]


def test_search_takes_text_literally(categorized):
    import_beneficiaries(categorized, [MARKET])
    assert search_beneficiaries(categorized, "%") == []
    with pytest.raises(ValueError):
        search_beneficiaries(categorized, " ")
```

- [ ] **Step 2: Run them.** Expected: import error for `import_beneficiaries`.
- [ ] **Step 3: Implement.** `name` and `categories` are required; `bank_names` and `accounts` are optional but at least one identifier is needed. Repeats within one list are merged. Categories are saved in the spelling of the `categories` table. An identifier in use raises `beneficiaries[1]: name "corner market 12" already belongs to Corner Market (id 1)`; an existing readable name (compared normalized, also within the batch) gives its id and says to use `update_beneficiaries`. Search compares in Python: normalized text in readable names, bank names and patterns, or normalized account text in accounts.
- [ ] **Step 4: Run the full suite.** Expected: all pass.
- [ ] **Step 5: Commit** "Link beneficiaries to bank names, accounts and categories".

---

### Task 3: The uncategorized list

**Files:**
- Modify: `src/kasblik/cash_flows.py` (`load_cash_flows`), `src/kasblik/model.py:63`, `src/kasblik/beneficiaries.py`
- Test: `tests/test_beneficiaries.py`

**Interfaces:**
- Consumes: `beneficiary_finder`, `normalized_name`, `normalized_account`; `household_keys`, `load_cash_flows`, `load_card_flows`, `TRADING212_DEPOSIT`.
- Produces: `UNKNOWN_PARTY = "unknown"` in `cash_flows.py`, used where the literal is now.
- Produces: `counterparty_account` (the other account's `iban` or `None`) on every dict from `load_cash_flows` and `load_card_flows`; always `None` for cards and Trading 212.
- Produces: `is_household(party: str, household: set[str]) -> bool` in `model.py`, used by `build_model` too.
- Produces: `expenditures(database) -> list[dict]`: cash flows and card flows with negative cents, without Trading 212 deposits and household transfers.
- Produces: `uncategorized_expenditures(database, limit=10) -> dict`:

```python
{
    "payees": [
        {
            "name": str,
            "payments": int,
            "total_cents": int,
            "first_date": str,
            "last_date": str,
            "descriptions": list[str],
            "accounts": [{"account": str, "other_payee_names": int}],
        }
    ],
    "remaining": int,
    "payments_without_name": int,
}
```

- [ ] **Step 1: Record the demo outputs before changing anything.** Use a new temporary folder and keep it for Step 5:

```bash
export KASBLIK_HOME="$(mktemp -d)"; demo/make-demo-data "$KASBLIK_HOME"
record() { ./kasblik forecast 12 --json; ./kasblik timeline 2025-01-01 2027-12-31 month; ./kasblik timeline 2026-10-01 2027-03-31 day; ./kasblik what-if 20000; ./kasblik budget-line 2; }
record > "$KASBLIK_HOME/before.txt"
```

- [ ] **Step 2: Write the failing tests.** Move `add_account` and `add_transaction` from `tests/test_imports_and_cash_flows.py` to `tests/conftest.py` and import them in both files. `pay_to(database, day, cents, party, account=None, description=None)` is a local helper that calls `add_transaction` on account `main` with `raw={"creditor_account": {"iban": account}}` when an account is given.

```python
@pytest.fixture
def spending(categorized):
    add_account(categorized, "main", "NL00TEST0000000001", "J. Doe")
    add_account(categorized, "joint", "NL00TEST0000000002", "A. Doe,J. Doe")
    pay_to(categorized, "2026-01-05", -1000, "KIOSK 1", "NL00TEST0000000050", "first")
    pay_to(categorized, "2026-02-05", -1500, "Kiosk 1", "NL00TEST0000000050", "second")
    pay_to(categorized, "2026-02-06", -9000, "Webshop", "NL00TEST0000000050")
    return categorized


def test_uncategorized_payments_are_grouped_per_payee(spending):
    result = uncategorized_expenditures(spending)
    assert result["payees"][0] == {
        "name": "Kiosk 1",
        "payments": 2,
        "total_cents": -2500,
        "first_date": "2026-01-05",
        "last_date": "2026-02-05",
        "descriptions": ["second", "first"],
        "accounts": [{"account": "NL00TEST0000000050", "other_payee_names": 1}],
    }
    assert (len(result["payees"]), result["remaining"], result["payments_without_name"]) == (2, 0, 0)


def test_known_beneficiaries_leave_the_list(spending):
    import_beneficiaries(spending, [{"name": "Kiosk", "bank_names": ["kiosk 1"], "categories": ["Groceries"]}])
    assert [payee["name"] for payee in uncategorized_expenditures(spending)["payees"]] == ["Webshop"]


def test_the_limit_counts_payees(spending):
    for number in range(12):
        pay_to(spending, "2026-03-01", -100, f"Shop {number:02}")
    assert (len(uncategorized_expenditures(spending)["payees"]), uncategorized_expenditures(spending)["remaining"]) == (10, 4)
    assert (len(uncategorized_expenditures(spending, 1)["payees"]), uncategorized_expenditures(spending, 1)["remaining"]) == (1, 13)


@pytest.mark.parametrize("limit", [0, 101, "10", True, None])
def test_the_limit_is_checked(spending, limit):
    with pytest.raises(ValueError, match="1 to 100"):
        uncategorized_expenditures(spending, limit)


def test_income_and_own_transfers_are_left_out(spending):
    pay_to(spending, "2026-03-01", 5000, "Employer")
    pay_to(spending, "2026-03-01", -5000, "Joint", "NL00TEST0000000002")
    pay_to(spending, "2026-03-01", -5000, "A. Doe", "NL00TEST0000000077")
    pay_to(spending, "2026-03-01", -5000, "Trading 212")
    assert {payee["name"] for payee in uncategorized_expenditures(spending)["payees"]} == {"Kiosk 1", "Webshop"}


def test_payments_without_a_name_are_counted_unless_their_account_is_known(spending):
    pay_to(spending, "2026-03-01", -100, None)
    pay_to(spending, "2026-03-02", -100, None, "NL00TEST0000000060")
    assert uncategorized_expenditures(spending)["payments_without_name"] == 2
    import_beneficiaries(spending, [{"name": "Parking", "accounts": ["NL00TEST0000000060"], "categories": ["Transport"]}])
    assert uncategorized_expenditures(spending)["payments_without_name"] == 1


def test_imported_card_purchases_are_listed(spending):
    add_account(spending, "card", None, "Credit card", source="card")
    add_transaction(spending, "card", "2026-03-01", -700, "Streaming", {"bank_transaction_code": {"description": "Purchase"}})
    assert "Streaming" in [payee["name"] for payee in uncategorized_expenditures(spending)["payees"]]
```

- [ ] **Step 3: Run them.** Expected: import error for `uncategorized_expenditures`.
- [ ] **Step 4: Implement.** Resolve each payment first, then group the rest by `normalized_name(party)`. A blank or `UNKNOWN_PARTY` party counts as without a name. `name` is the latest spelling; `descriptions` are the three latest different non-empty ones; `other_payee_names` counts the other names in all `expenditures` using that account. Order by most payments, then largest amount, then name. The limit must be an `int`, not a `bool`, from 1 to 100.
- [ ] **Step 5: Run the full suite, then** `record | diff "$KASBLIK_HOME/before.txt" -` in the same shell or with the same `KASBLIK_HOME`. Expected: all tests pass and the diff is empty.
- [ ] **Step 6: Commit** "List spending without a known beneficiary".

---

### Task 4: Updates and patterns

**Files:**
- Modify: `src/kasblik/beneficiaries.py`
- Test: `tests/test_beneficiaries.py`

**Interfaces:**
- Consumes: everything from Tasks 1 to 3; the `spending` fixture and `pay_to`.
- Produces: `update_beneficiaries(database, updates: list[dict]) -> list[dict]`. Each update has `id` and any of `name`, `bank_names`, `accounts`, `patterns`, `categories`. Returns the updated beneficiaries in the usual shape plus `pattern_matches: {pattern: [payee names]}`, with sorted normalized names.
- Changes: `beneficiary_finder` now goes exact name, pattern, account.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.fixture
def kiosk(spending):
    pay_to(spending, "2026-03-01", -100, "KIOSK 2")
    [beneficiary] = import_beneficiaries(spending, [{"name": "Kiosk", "bank_names": ["KIOSK 1"], "categories": ["Groceries"]}])
    return beneficiary


def test_an_update_replaces_only_the_given_lists(spending, kiosk):
    [updated] = update_beneficiaries(spending, [{"id": kiosk["id"], "bank_names": ["KIOSK 2"], "categories": ["Transport", "Groceries"]}])
    assert updated == {**kiosk, "bank_names": ["kiosk 2"], "categories": ["Groceries", "Transport"], "pattern_matches": {}}
    assert beneficiary_finder(spending)("KIOSK 1", None) is None


def test_a_pattern_covers_changing_names_and_reports_them(spending, kiosk):
    [updated] = update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": ["KIOSK *"]}])
    assert updated["pattern_matches"] == {"kiosk *": ["kiosk 1", "kiosk 2"]}
    assert beneficiary_finder(spending)("Kiosk 777", None) == kiosk["id"]
    assert beneficiary_finder(spending)("My Kiosk 777", None) is None


@pytest.mark.parametrize("pattern", ["*", "k*", "KIOSK 1", "WEBSHOP*", " "])
def test_patterns_that_are_too_broad_or_not_needed_are_refused(spending, kiosk, pattern):
    with pytest.raises(ValueError, match=r"beneficiaries\[0\]"):
        update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": [pattern]}])


def test_match_order_is_exact_name_then_longest_pattern_then_account(spending, kiosk):
    for name in ("KIOSK NORTH 1", "KIOSK NORTH 2"):
        pay_to(spending, "2026-03-02", -100, name)
    north, single = import_beneficiaries(
        spending,
        [
            {"name": "Kiosk North", "accounts": ["NL00TEST0000000088"], "categories": ["Groceries"]},
            {"name": "Single", "bank_names": ["KIOSK NORTH 9"], "categories": ["Groceries"]},
        ],
    )
    update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": ["KIOSK *"]}, {"id": north["id"], "patterns": ["KIOSK NORTH *"]}])
    find = beneficiary_finder(spending)
    assert find("KIOSK NORTH 9", None) == single["id"]
    assert find("KIOSK NORTH 5", None) == north["id"]
    assert find("KIOSK 5", "NL00TEST0000000088") == kiosk["id"]


def test_everything_but_the_star_is_literal(spending, kiosk):
    for name in ("PAY *CAFE [1]", "PAY *CAFE [2]"):
        pay_to(spending, "2026-03-02", -100, name)
    update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": ["PAY *CAFE [*]"]}])
    find = beneficiary_finder(spending)
    assert find("PAY *CAFE [3]", None) == kiosk["id"]
    assert find("PAY *CAFE 3", None) is None


def test_a_name_can_move_between_beneficiaries_in_one_call(spending, kiosk):
    [other] = import_beneficiaries(spending, [{"name": "Other", "bank_names": ["OTHER"], "categories": ["Groceries"]}])
    update_beneficiaries(spending, [{"id": other["id"], "bank_names": ["OTHER", "KIOSK 1"]}, {"id": kiosk["id"], "bank_names": ["KIOSK 2"]}])
    assert beneficiary_finder(spending)("KIOSK 1", None) == other["id"]


@pytest.mark.parametrize(
    "changes",
    [{"id": 999}, {"id": "1"}, {"bank_names": []}, {"categories": []}, {"categories": ["Travel"]}, {"names": ["KIOSK 2"]}, {"bank_names": "KIOSK 2"}, {"name": "Other"}, {"bank_names": ["OTHER"]}],
)
def test_a_refused_update_saves_nothing(spending, kiosk, changes):
    [other] = import_beneficiaries(spending, [{"name": "Other", "bank_names": ["OTHER"], "categories": ["Groceries"]}])
    with pytest.raises(ValueError, match=r"beneficiaries\[1\]"):
        update_beneficiaries(spending, [{"id": other["id"], "name": "Renamed"}, {"id": kiosk["id"], **changes}])
    assert {beneficiary["name"] for beneficiary in search_beneficiaries(spending, "o")} == {"Kiosk", "Other"}
```

In the last test, `{"name": "Other"}` must be refused because names are compared with the stored state before the call as well as with the batch. `{"bank_names": []}` is refused because no identifier is left.

- [ ] **Step 2: Run them.** Expected: import error for `update_beneficiaries`.
- [ ] **Step 3: Implement.** `PATTERN_MINIMUM_CHARACTERS = 3` letters or digits and `PATTERN_MINIMUM_NAMES = 2`. A pattern needs a `*` and must fully match a normalized name; build the expression from `re.escape` on the parts between stars, not `fnmatch`, which gives `?` and `[` a meaning. Names to check come from `expenditures(database)`. Only patterns the beneficiary doesn't have yet are checked. First remove all replaced identifiers of the whole batch, then add the new ones, so names can move. The most characters other than `*` wins, then the lowest id. Refuse an id given twice, and an update with nothing to change.
- [ ] **Step 4: Run the full suite.** Expected: all pass.
- [ ] **Step 5: Commit** "Update beneficiaries and allow patterns as an exception".

---

### Task 5: MCP tools and documentation

**Files:**
- Modify: `src/kasblik/mcp_server.py`, `README.md`, `docs/agents.md`, `AGENTS.md`
- Test: `tests/test_agent_interfaces.py`

**Interfaces:**
- Consumes: `create_categories`, `list_categories`, `import_beneficiaries`, `search_beneficiaries`, `update_beneficiaries`, `uncategorized_expenditures`.
- Produces these tools:

| Tool | Arguments | Reply |
|---|---|---|
| `list_categories` | none | `{"categories": [...]}` |
| `create_categories` | `categories` | `{"categories": [...]}` |
| `list_uncategorized_expenditures` | `limit` (optional) | the dict from Task 3 |
| `import_beneficiaries` | `beneficiaries` | `{"beneficiaries": [...]}` |
| `search_beneficiaries` | `text` | `{"beneficiaries": [...]}` |
| `update_beneficiaries` | `beneficiaries` | `{"beneficiaries": [...]}` |

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run them.** Expected: `KeyError: 'list_uncategorized_expenditures'` and failed assertions.
- [ ] **Step 3: Implement the tools.** Handlers follow the existing `(database, arguments)` form; `call_tool` also catches `sqlite3.Error`. Schemas list every field with `additionalProperties: false` on the entries, `limit` with minimum 1, maximum 100 and "default 10". Use these texts:

  - Added to `INSTRUCTIONS`: `To categorize spending, call list_categories at least once before labelling anything, then work through list_uncategorized_expenditures. Categories and beneficiaries don't change the forecast or the budget.`
  - `list_categories`: `The user's spending categories with their descriptions and how many beneficiaries each has. Call this at least once before you start labelling.`
  - `create_categories`: `Add categories, each with a unique short name (at most 30 characters) and a description of what belongs in it. Call list_categories first and reuse a category that fits.`
  - `list_uncategorized_expenditures`: `Spending whose payee isn't linked to a known beneficiary, one row per payee, most payments first. An account with other_payee_names above 0 is shared, often by a payment processor: don't link it.`
  - `import_beneficiaries`: `Add new beneficiaries: name (natural and readable), bank_names (exactly as listed), accounts and categories. Call list_categories at least once before labelling, and search_beneficiaries to see if the beneficiary is already known. Saves everything or nothing.`
  - `search_beneficiaries`: `Find known beneficiaries by part of their name, bank names, patterns or account number. Gives the ids that update_beneficiaries needs.`
  - `update_beneficiaries`: `Change beneficiaries by id. A list you give replaces the old one, so include what should stay; fields you leave out don't change. Call list_categories at least once before labelling. Link exact bank_names first; only when a payee's name keeps changing, add a pattern, where * stands for any text. Check pattern_matches in the reply. Saves everything or nothing.`

- [ ] **Step 4: Update the docs.** `README.md`: replace the "No categories." limitation with "**Categories only through an agent.**", saying banks don't send merchant categories, a connected agent can label beneficiaries, and the dashboard and forecast don't use the labels yet. `docs/agents.md`: six rows in the MCP tool table, a row in "The agent can" for labelling, and one entry under "Answering questions well" on working through the list. `AGENTS.md`: `beneficiaries.py` in the map.
- [ ] **Step 5: Run both suites:** `.venv/bin/python -m pytest` and `node --test "tests/*.test.mjs"`. Expected: all pass.
- [ ] **Step 6: Commit** "Let agents categorize spending through the MCP server".
