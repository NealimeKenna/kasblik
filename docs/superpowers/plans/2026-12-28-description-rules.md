# Description Rules Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Recognise the real shop behind a payment company by combining the payee name with the payment's description.

**Architecture:** One new table holds rules of payee name plus description pattern. `beneficiary_finder` checks them before names, patterns and accounts. Import and update accept and report rules through the existing MCP tools.

**Tech Stack:** Python 3.11+, standard library `sqlite3` and `re`, pytest.

**Spec:** `docs/superpowers/specs/2026-12-28-description-rules-design.md`

## Global Constraints

- Standard library only; no new dependencies. Must work on Linux, macOS and Windows.
- No code comments or docstrings. Names written out: no abbreviations, no single letters, also not in loops.
- Logic inline unless used more than once. No dead code.
- Never run against the user's data: tests use the `database` and `demo` fixtures; manual runs set `KASBLIK_HOME` to a temporary folder. Never run `sync`. Only made-up names, accounts and amounts.
- The forecast, budget and timelines don't change; `model.py` and `cash_flows.py` stay as they are.
- A write call saves everything or nothing. Bad input raises `ValueError` with a message naming the entry, such as `beneficiaries[1]: ...`.
- Match order: description rule, exact name, name pattern, account.
- Commit messages: imperative summary, then the why if it isn't obvious, ending with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`. Don't push.
- Work in the worktree on branch `description-rules`. Tests: `.venv/bin/python -m pytest`, after `python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"`. Baseline: 264 passed.

## Review Focus

- A description without stars (`photo shop`) that only occurs inside a longer text must be refused with a hint about `*`, not saved as a rule that never matches. Task 1.
- Bank descriptions contain line breaks and double spaces; a rule must still match. Task 1.
- A payment without a description must go to the exact name or stay uncategorized, without an error. Task 1.
- Sending a saved rule back after its payments are gone must work. Task 2.
- A payee whose payments all go to rules must not be reported as claimed by a name pattern or account. Task 2.

## Files

| File | Change |
|---|---|
| `src/kasblik/database.py` | One table in `SCHEMA` |
| `src/kasblik/beneficiaries.py` | Checking, storing, matching, searching and reporting rules |
| `src/kasblik/mcp_server.py` | `description_rules` in two schemas, four tool descriptions |
| `tests/test_beneficiaries.py`, `tests/test_agent_interfaces.py` | Tests |
| `docs/agents.md` | Docs |

---

### Task 1: Import and match description rules

**Files:**
- Modify: `src/kasblik/database.py` (`SCHEMA`), `src/kasblik/beneficiaries.py`
- Test: `tests/test_beneficiaries.py`

**Interfaces:**
- Produces: `beneficiary_finder(database)` returns `find(party, account, description)`; all three required, `description` may be `""`.
- Produces: `checked_rules(values, label: str) -> list[dict]`, normalized, without repeats, sorted by `bank_name` then `description`.
- Produces: `add_rules(database, beneficiary_id, rules, label, batch_ids)`, which refuses a rule that already has an owner and inserts the rest.
- Produces: `rule_payments(rule, payments) -> list[dict]`: payments whose normalized party is the rule's `bank_name` and whose normalized description fully matches its pattern.
- Produces: every beneficiary from `read_beneficiaries` has `"description_rules": [{"bank_name": ..., "description": ...}]`, sorted the same way.

Table, added to `SCHEMA`:

```sql
CREATE TABLE IF NOT EXISTS beneficiary_description_rules (
    bank_name TEXT NOT NULL,
    description TEXT NOT NULL,
    beneficiary_id INTEGER NOT NULL REFERENCES beneficiaries(id),
    PRIMARY KEY (bank_name, description)
);
```

- [ ] **Step 1: Write the failing tests**

```python
PHOTO_RULE = {"bank_name": "PAYWELL", "description": "*Photo Shop*"}
PHOTO_SHOP = {"name": "Photo Shop", "description_rules": [PHOTO_RULE], "categories": ["Groceries"]}


@pytest.fixture
def paywell(spending):
    pay_to(spending, "2026-03-01", -1200, "PAYWELL", "NL00TEST0000000080", "AB12 PHOTO\n Shop 5")
    pay_to(spending, "2026-03-02", -900, "Paywell", "NL00TEST0000000080", "CD34 Toy Shop")
    pay_to(spending, "2026-03-03", -300, "Paywell", "NL00TEST0000000080")
    return spending


def test_a_description_rule_labels_only_the_payments_it_describes(paywell):
    [photo_shop] = import_beneficiaries(paywell, [PHOTO_SHOP])
    assert photo_shop["description_rules"] == [{"bank_name": "paywell", "description": "*photo shop*"}]
    find = beneficiary_finder(paywell)
    assert find("PayWell", None, "XY99  photo\nSHOP 7") == photo_shop["id"]
    assert find("PAYWELL", None, "CD34 Toy Shop") is None
    assert find("PAYWELL", None, "") is None
    assert find("A friend", None, "photo shop") is None


def test_purchases_no_rule_covers_stay_in_the_list(paywell):
    import_beneficiaries(paywell, [PHOTO_SHOP])
    [remaining] = [payee for payee in uncategorized_expenditures(paywell)["payees"] if payee["name"] == "Paywell"]
    assert (remaining["payments"], remaining["total_cents"], remaining["descriptions"]) == (2, -1200, ["CD34 Toy Shop"])


def test_a_description_rule_goes_before_the_exact_name(paywell):
    photo_shop, company = import_beneficiaries(
        paywell, [PHOTO_SHOP, {"name": "Paywell", "bank_names": ["PAYWELL"], "categories": ["Groceries"]}]
    )
    find = beneficiary_finder(paywell)
    assert find("PAYWELL", None, "AB12 photo shop") == photo_shop["id"]
    assert find("PAYWELL", None, "CD34 Toy Shop") == company["id"]
    assert find("PAYWELL", None, "") == company["id"]


def test_the_most_literal_description_rule_wins(paywell):
    shops, photo_shop = import_beneficiaries(
        paywell,
        [{"name": "Shops", "description_rules": [{**PHOTO_RULE, "description": "*shop*"}], "categories": ["Groceries"]}, PHOTO_SHOP],
    )
    find = beneficiary_finder(paywell)
    assert find("PAYWELL", None, "AB12 photo shop") == photo_shop["id"]
    assert find("PAYWELL", None, "CD34 Toy Shop") == shops["id"]


@pytest.mark.parametrize(
    ("rules", "message"),
    [
        (PHOTO_RULE, "must be a list"),
        (["*photo shop*"], "bank_name and a description"),
        ([{"bank_name": "PAYWELL"}], "bank_name and a description"),
        ([{**PHOTO_RULE, "account": "NL00TEST0000000080"}], "bank_name and a description"),
        ([{**PHOTO_RULE, "bank_name": " "}], "non-empty"),
        ([{**PHOTO_RULE, "description": "*"}], "at least 3 letters or digits"),
        ([{**PHOTO_RULE, "description": "photo shop"}], "put * around"),
        ([{**PHOTO_RULE, "bank_name": "Kiosk 1"}], "matches no payment"),
        ([{**PHOTO_RULE, "bank_name": "Unknown"}], "is not a name"),
        ([{"bank_name": "paywell", "description": "*TOY  shop"}], "already belongs to Toy Shop"),
        ([{**PHOTO_RULE, "description": "*shop 5"}], "already used by beneficiaries[0]"),
        ([], "bank name, account or description rule"),
    ],
)
def test_a_refused_description_rule_saves_none_of_the_batch(paywell, rules, message):
    toy_rule = {"bank_name": "PAYWELL", "description": "*toy shop"}
    import_beneficiaries(paywell, [{"name": "Toy Shop", "description_rules": [toy_rule], "categories": ["Groceries"]}])
    first = {"name": "First", "description_rules": [{**PHOTO_RULE, "description": "*shop 5"}], "categories": ["Groceries"]}
    with pytest.raises(ValueError, match=r"beneficiaries\[1\]") as refusal:
        import_beneficiaries(paywell, [first, {**PHOTO_SHOP, "description_rules": rules}])
    assert message in str(refusal.value)
    assert beneficiary_finder(paywell)("PAYWELL", None, "AB12 photo shop 5") is None
```

In the existing tests:
- Give every direct call of the finder a third argument `""`.
- In `test_a_refused_beneficiary_saves_none_of_the_batch`, change the expected `"bank name or account"` to `"bank name, account or description rule"`.
- In `test_an_older_database_gets_the_new_tables`, add `assert search_beneficiaries(opened, "anything") == []`.

- [ ] **Step 2: Run the tests to see them fail**

Run: `.venv/bin/python -m pytest tests/test_beneficiaries.py -q`
Expected: FAIL; the new tests with "unknown fields: description_rules", the changed ones on the number of arguments of `find`.

- [ ] **Step 3: Implement**

- `IMPORT_FIELDS` gains `"description_rules"`.
- `checked_rules` normalizes `bank_name` with `normalized_name` and `description` with `normalized_pattern`. Messages: `{label} must be a list`; `{label} entries need a bank_name and a description, and nothing else`; `{label}: description "{description}" needs at least 3 letters or digits` (use `PATTERN_MINIMUM_CHARACTERS`). For a name in `NAMELESS_PARTIES`, the message `add_identifiers` already gives.
- `add_rules` uses `refuse_repeat_within_batch(label, "description", ...)`, then `{label}: description "{description}" for "{bank_name}" already belongs to {name} (id {id})`.
- `import_beneficiaries` refuses a rule without `rule_payments`: `{label}: description "{description}" matches no payment to "{bank_name}"; put * around text that is only part of the description`. Its last check becomes `{label} needs at least one bank name, account or description rule`. Load `expenditures(database)` once per call.
- `beneficiary_finder` reads the rules once, grouped by `bank_name`, sorted like the patterns: most literal characters first, then lowest beneficiary id. `find` checks them inside the existing "has a name" condition, before the exact name. Compile each expression once, not per payment.
- `uncategorized_expenditures` passes `payment["description"]`. The two name-based reports, `pattern_matches` and `account_matches`, pass `""` for now; Task 2 changes them.

- [ ] **Step 4: Run all Python tests**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/kasblik/database.py src/kasblik/beneficiaries.py tests/test_beneficiaries.py
git commit -m "Recognise a beneficiary by payee name and description"
```

---

### Task 2: Update, search and report rules

**Files:**
- Modify: `src/kasblik/beneficiaries.py`
- Test: `tests/test_beneficiaries.py`

**Interfaces:**
- Consumes: `checked_rules`, `add_rules`, `rule_payments` and `find(party, account, description)` from Task 1.
- Produces: `update_beneficiaries` accepts `description_rules`.
- Produces: `with_rule_matches(beneficiaries, payments, find) -> list[dict]`, used by import and update. It adds `"rule_matches": [{"bank_name", "description", "payments", "examples"}]`, one entry per rule in the order of `description_rules`. `payments` counts the rule's payments for which `find` gives this beneficiary; `examples` has at most `DESCRIPTIONS_PER_PAYEE` different original descriptions, newest first.

- [ ] **Step 1: Write the failing tests**

```python
def test_rule_matches_show_what_a_rule_claims(paywell):
    pay_to(paywell, "2026-03-04", -500, "PAYWELL", description="EF56 Photo Shop")
    [photo_shop] = import_beneficiaries(paywell, [PHOTO_SHOP])
    matches = [{"bank_name": "paywell", "description": "*photo shop*", "payments": 2, "examples": ["EF56 Photo Shop", "AB12 PHOTO\n Shop 5"]}]
    assert photo_shop["rule_matches"] == matches
    [updated] = update_beneficiaries(paywell, [{"id": photo_shop["id"], "name": "Photos"}])
    assert (updated["rule_matches"], updated["description_rules"]) == (matches, photo_shop["description_rules"])


def test_rule_matches_leave_out_payments_another_beneficiary_wins(paywell):
    import_beneficiaries(paywell, [PHOTO_SHOP])
    shop_rule = {"bank_name": "PAYWELL", "description": "*shop*"}
    [shops] = import_beneficiaries(paywell, [{"name": "Shops", "description_rules": [shop_rule], "categories": ["Groceries"]}])
    [match] = shops["rule_matches"]
    assert (match["payments"], match["examples"]) == (1, ["CD34 Toy Shop"])


def test_an_exact_name_can_be_replaced_by_a_description_rule(paywell):
    [shop] = import_beneficiaries(paywell, [{"name": "Photo Shop", "bank_names": ["PAYWELL"], "categories": ["Groceries"]}])
    [updated] = update_beneficiaries(paywell, [{"id": shop["id"], "bank_names": [], "description_rules": [PHOTO_RULE]}])
    assert (updated["bank_names"], len(updated["description_rules"])) == ([], 1)
    find = beneficiary_finder(paywell)
    assert find("PAYWELL", None, "photo shop") == shop["id"]
    assert find("PAYWELL", None, "CD34 Toy Shop") is None


def test_a_description_rule_can_move_between_beneficiaries_in_one_call(paywell):
    photo_shop, other = import_beneficiaries(paywell, [PHOTO_SHOP, {"name": "Other", "bank_names": ["OTHER"], "categories": ["Groceries"]}])
    update_beneficiaries(
        paywell,
        [{"id": other["id"], "description_rules": [PHOTO_RULE]}, {"id": photo_shop["id"], "bank_names": ["PHOTO"], "description_rules": []}],
    )
    assert beneficiary_finder(paywell)("PAYWELL", None, "photo shop") == other["id"]


def test_a_saved_description_rule_may_be_sent_back_after_its_payments_are_gone(paywell):
    [photo_shop] = import_beneficiaries(paywell, [PHOTO_SHOP])
    paywell.execute("DELETE FROM transactions WHERE counterparty = 'PAYWELL'")
    [resent] = update_beneficiaries(paywell, [{"id": photo_shop["id"], "description_rules": photo_shop["description_rules"]}])
    assert resent["rule_matches"] == [{"bank_name": "paywell", "description": "*photo shop*", "payments": 0, "examples": []}]


@pytest.mark.parametrize(
    "changes",
    [
        {"description_rules": []},
        {"description_rules": [{**PHOTO_RULE, "description": "*garden*"}]},
        {"description_rules": [{**PHOTO_RULE, "description": "*toy shop"}]},
        {"name": "Renamed", "description_rules": "*photo shop*"},
    ],
)
def test_a_refused_rule_update_saves_nothing(paywell, changes):
    toy_rule = {"bank_name": "PAYWELL", "description": "*toy shop"}
    photo_shop, toy_shop = import_beneficiaries(
        paywell, [PHOTO_SHOP, {"name": "Toy Shop", "description_rules": [toy_rule], "categories": ["Groceries"]}]
    )
    before = search_beneficiaries(paywell, "shop")
    with pytest.raises(ValueError, match=r"beneficiaries\[1\]"):
        update_beneficiaries(paywell, [{"id": toy_shop["id"], "name": "Toys"}, {"id": photo_shop["id"], **changes}])
    assert len(before) == 2
    assert search_beneficiaries(paywell, "shop") == before


@pytest.mark.parametrize("text", ["PayWell", "photo shop"])
def test_search_looks_in_description_rules(paywell, text):
    import_beneficiaries(paywell, [{**PHOTO_SHOP, "name": "Pictures"}])
    assert [found["name"] for found in search_beneficiaries(paywell, text)] == ["Pictures"]


def test_payees_that_only_go_to_rules_are_not_reported_as_claimed(paywell, kiosk):
    pay_to(paywell, "2026-03-04", -500, "PAYWELL TWO", "NL00TEST0000000081", "Photo Shop")
    pay_to(paywell, "2026-03-04", -500, "PAYWELL THREE", "NL00TEST0000000081", "Garden")
    import_beneficiaries(paywell, [{**PHOTO_SHOP, "description_rules": [{**PHOTO_RULE, "bank_name": "PAYWELL TWO"}]}])
    [by_account] = update_beneficiaries(paywell, [{"id": kiosk["id"], "accounts": ["NL00TEST0000000081"]}])
    assert by_account["account_matches"] == {"NL00TEST0000000081": ["paywell three"]}
    [by_pattern] = update_beneficiaries(paywell, [{"id": kiosk["id"], "accounts": [], "patterns": ["PAYWELL T*"]}])
    assert by_pattern["pattern_matches"] == {"paywell t*": ["paywell three"]}
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `.venv/bin/python -m pytest tests/test_beneficiaries.py -q`
Expected: FAIL on the missing `rule_matches` and "unknown fields: description_rules".

- [ ] **Step 3: Implement**

- `UPDATE_FIELDS` gains `"description_rules"`. Rules follow the same steps as the identifiers: check, delete the old ones of every updated beneficiary, then add with `add_rules`. A rule not yet in `stored` needs `rule_payments`, with the same message as in import.
- The check that something is left counts `description_rules` too; its message becomes `{label} needs at least one bank name, account, pattern or description rule`.
- `search_beneficiaries` also looks in each rule's `bank_name` and `description`.
- `account_matches` lists a payee name if at least one of its payments goes to this beneficiary with the account and wouldn't without it, using that payment's description. `pattern_matches` lists a covered name if at least one of its payments goes to this beneficiary, also using the description. `payee_names_per_account` stays for the uncategorized list.

- [ ] **Step 4: Run all Python tests**

Run: `.venv/bin/python -m pytest -q`
Expected: PASS, including the unchanged tests for `account_matches` and `pattern_matches`.

- [ ] **Step 5: Commit**

```bash
git add src/kasblik/beneficiaries.py tests/test_beneficiaries.py
git commit -m "Update, search and report description rules"
```

---

### Task 3: MCP tools and docs

**Files:**
- Modify: `src/kasblik/mcp_server.py`, `docs/agents.md`
- Test: `tests/test_agent_interfaces.py`

**Interfaces:**
- Consumes: `description_rules` and `rule_matches` from Tasks 1 and 2.
- Produces: `BENEFICIARY_PROPERTIES["description_rules"]`, an array of objects with required strings `bank_name` and `description` and `additionalProperties: False`; import and update both use `BENEFICIARY_PROPERTIES`.

- [ ] **Step 1: Write the failing tests**

```python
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
```

- [ ] **Step 2: Run the tests to see them fail**

Run: `.venv/bin/python -m pytest tests/test_agent_interfaces.py -q`
Expected: the first new test passes already, because the handlers forward their input; the second FAILS with `KeyError: 'description_rules'`.

- [ ] **Step 3: Implement the schema and the tool descriptions**

Add these sentences:

- `list_uncategorized_expenditures`: "If the payee is a payment or ticket company and the descriptions name the real shop, use description_rules instead of linking the payee's name."
- `import_beneficiaries`, whose list of fields becomes "bank_names (exactly as listed), accounts, description_rules or a mix": "A description rule links only the payments to one bank_name whose whole description matches, where * stands for any text, such as *photo shop*; use it when the payee is a payment company. It must match a payment already in the data; check rule_matches in the reply."
- `update_beneficiaries`: "Use description_rules when one payee name covers several shops; they go before bank_names." Its last check sentence becomes "Check rule_matches, pattern_matches and account_matches in the reply."
- `search_beneficiaries`: name description rules among the things it searches.

- [ ] **Step 4: Update `docs/agents.md`**

- Table: `import_beneficiaries` mentions rules on payee and description; `update_beneficiaries` becomes "Change beneficiaries, add a pattern for a payee whose name keeps changing, or a rule on the description for a payment company".
- "Categorize my spending" gains: "If a payment company hides the real shop, use a description rule instead of linking the company's name."

- [ ] **Step 5: Run both test suites**

Run: `.venv/bin/python -m pytest -q` and `node --test "tests/*.test.mjs"`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/kasblik/mcp_server.py docs/agents.md tests/test_agent_interfaces.py
git commit -m "Let agents label payments by description through the MCP"
```
