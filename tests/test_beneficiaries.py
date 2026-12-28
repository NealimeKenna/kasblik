import sqlite3

import pytest
from conftest import add_account, add_transaction

from kasblik.beneficiaries import (
    beneficiary_finder,
    create_categories,
    import_beneficiaries,
    list_categories,
    search_beneficiaries,
    uncategorized_expenditures,
    update_beneficiaries,
)
from kasblik.database import open_database

GROCERIES = {"name": "Groceries", "description": "Food and household supplies from supermarkets"}
TRANSPORT = {"name": "Transport", "description": "Public transport, fuel and parking"}
MARKET = {"name": "Corner Market", "bank_names": ["CORNER MARKET 12", "Corner  Market 34"], "accounts": ["nl00 test 0000 0000 11"], "categories": ["groceries"]}


@pytest.fixture
def categorized(database):
    create_categories(database, [GROCERIES, TRANSPORT])
    return database


def pay_to(database, day, cents, party, account=None, description=None):
    raw = {"creditor_account": {"iban": account}} if account else None
    add_transaction(database, "main", day, cents, party, raw, description=description)


@pytest.fixture
def spending(categorized):
    add_account(categorized, "main", "NL00TEST0000000001", "J. Doe")
    add_account(categorized, "joint", "NL00TEST0000000002", "A. Doe,J. Doe")
    pay_to(categorized, "2026-01-05", -1000, "KIOSK 1", "NL00TEST0000000050", "first")
    pay_to(categorized, "2026-02-05", -1500, "Kiosk 1", "NL00TEST0000000050", "second")
    pay_to(categorized, "2026-02-06", -9000, "Webshop", "NL00TEST0000000050")
    return categorized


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


@pytest.mark.parametrize("refused", [[], None, GROCERIES])
def test_categories_must_be_a_non_empty_list(database, refused):
    with pytest.raises(ValueError, match="categories must be a non-empty list"):
        create_categories(database, refused)


def test_category_names_ignore_capitals_beyond_ascii(database):
    create_categories(database, [{"name": "Énergie", "description": "Gas and power"}])
    with pytest.raises(ValueError, match="already exists"):
        create_categories(database, [{"name": "énergie", "description": "Again"}])


def test_a_category_name_of_30_characters_is_accepted(database):
    [category] = create_categories(database, [{"name": "x" * 30, "description": "Just fits"}])
    assert category["name"] == "x" * 30


def test_import_keeps_several_names_and_accounts(categorized):
    [market] = import_beneficiaries(categorized, [MARKET])
    assert market == {
        "id": market["id"],
        "name": "Corner Market",
        "bank_names": ["corner market 12", "corner market 34"],
        "accounts": ["NL00TEST0000000011"],
        "patterns": [],
        "description_rules": [],
        "categories": ["Groceries"],
        "account_matches": {"NL00TEST0000000011": []},
        "rule_matches": [],
    }
    assert [category["beneficiaries"] for category in list_categories(categorized)] == [1, 0]


def test_import_merges_repeats_and_sorts_lists(categorized):
    [station] = import_beneficiaries(
        categorized,
        [{"name": " Station  Shop ", "bank_names": ["SHOP B", "shop a", "Shop  A"], "categories": ["transport", "Groceries", "TRANSPORT"]}],
    )
    assert station["name"] == "Station Shop"
    assert station["bank_names"] == ["shop a", "shop b"]
    assert station["accounts"] == []
    assert station["categories"] == ["Groceries", "Transport"]


def test_a_linked_category_is_counted_whatever_its_capitals_beyond_ascii(database):
    create_categories(database, [{"name": "Énergie", "description": "Gas and power"}])
    [supplier] = import_beneficiaries(database, [{"name": "Supplier", "bank_names": ["SUPPLIER"], "categories": ["énergie"]}])
    assert supplier["categories"] == ["Énergie"]
    assert list_categories(database)[0]["beneficiaries"] == 1


def test_names_are_matched_before_accounts(categorized):
    railway = {"name": "Railway", "bank_names": ["RAILWAY"], "categories": ["Transport"]}
    market, train = import_beneficiaries(categorized, [MARKET, railway])
    find = beneficiary_finder(categorized)
    assert find("corner market 34", None, "") == market["id"]
    assert find("Something else", "NL00TEST0000000011", "") == market["id"]
    assert find("Railway", "NL00TEST0000000011", "") == train["id"]
    assert find("Corner Market 99", None, "") is None


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"categories": ["Travel"]}, "create_categories"),
        ({"categories": []}, "category"),
        ({"bank_names": [], "accounts": []}, "bank name, account or description rule"),
        ({"bank_names": "KIOSK"}, "list"),
        ({"bank_names": [" "]}, "non-empty"),
        ({"names": ["KIOSK"]}, "names"),
        ({"patterns": ["KIOSK*"]}, "update_beneficiaries"),
        ({"bank_names": ["corner market 12"]}, "Corner Market"),
        ({"name": "corner market"}, "update_beneficiaries"),
        ({"accounts": ["NL00 TEST 0000 0000 11"]}, "Corner Market"),
        ({"name": "RAILWAY"}, "already used by beneficiaries[0]"),
        ({"bank_names": ["railway"]}, "already used by beneficiaries[0]"),
    ],
)
def test_a_refused_beneficiary_saves_none_of_the_batch(categorized, changes, message):
    import_beneficiaries(categorized, [MARKET])
    railway = {"name": "Railway", "bank_names": ["RAILWAY"], "categories": ["Transport"]}
    kiosk = {"name": "Kiosk", "bank_names": ["KIOSK"], "categories": ["Groceries"], **changes}
    with pytest.raises(ValueError, match=r"beneficiaries\[1\]") as refusal:
        import_beneficiaries(categorized, [railway, kiosk])
    assert message in str(refusal.value)
    assert beneficiary_finder(categorized)("RAILWAY", None, "") is None


@pytest.mark.parametrize("refused", [[], None, MARKET])
def test_beneficiaries_must_be_a_non_empty_list(categorized, refused):
    with pytest.raises(ValueError, match="beneficiaries must be a non-empty list"):
        import_beneficiaries(categorized, refused)


def test_a_beneficiary_must_be_an_object(categorized):
    with pytest.raises(ValueError, match=r"beneficiaries\[0\]"):
        import_beneficiaries(categorized, ["Kiosk"])


@pytest.mark.parametrize("text", ["corner", "MARKET 34", "TEST 0000", "test00000000"])
def test_search_finds_names_and_accounts(categorized, text):
    import_beneficiaries(categorized, [MARKET])
    assert [beneficiary["name"] for beneficiary in search_beneficiaries(categorized, text)] == ["Corner Market"]


def test_search_sorts_by_name(categorized):
    import_beneficiaries(
        categorized,
        [{"name": name, "bank_names": [f"{name} shop"], "categories": ["Groceries"]} for name in ["delta", "Alpha"]],
    )
    assert [beneficiary["name"] for beneficiary in search_beneficiaries(categorized, "shop")] == ["Alpha", "delta"]


def test_search_takes_text_literally(categorized):
    import_beneficiaries(categorized, [MARKET])
    assert search_beneficiaries(categorized, "%") == []
    with pytest.raises(ValueError):
        search_beneficiaries(categorized, " ")


def test_an_older_database_gets_the_new_tables(tmp_path, monkeypatch):
    path = tmp_path / "older.db"
    with sqlite3.connect(path) as older:
        older.execute("CREATE TABLE accounts (id TEXT PRIMARY KEY, source TEXT NOT NULL, bank TEXT NOT NULL, name TEXT, iban TEXT, currency TEXT)")
        older.execute("INSERT INTO accounts VALUES ('main', 'enable_banking', 'Test Bank', 'J. Doe', NULL, 'EUR')")
    monkeypatch.setattr("kasblik.database.DATABASE", str(path))
    opened = open_database()
    assert list_categories(opened) == []
    assert search_beneficiaries(opened, "anything") == []
    assert opened.execute("SELECT name FROM accounts").fetchone()[0] == "J. Doe"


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


@pytest.mark.parametrize(
    ("repeated", "message"),
    [
        ({"name": "kiosk", "bank_names": ["OTHER"]}, 'name "kiosk" is already used by beneficiaries[0]'),
        ({"name": "Other", "bank_names": ["Kiosk  1"]}, 'name "kiosk 1" is already used by beneficiaries[0]'),
        ({"name": "Other", "accounts": ["nl00 test 0000 0000 50"]}, 'account "NL00TEST0000000050" is already used by beneficiaries[0]'),
    ],
)
def test_a_repeat_within_an_import_names_the_earlier_entry(categorized, repeated, message):
    kiosk = {"name": "Kiosk", "bank_names": ["KIOSK 1"], "accounts": ["NL00TEST0000000050"], "categories": ["Groceries"]}
    with pytest.raises(ValueError) as refusal:
        import_beneficiaries(categorized, [kiosk, {**repeated, "categories": ["Groceries"]}])
    assert str(refusal.value) == f"beneficiaries[1]: {message}"


def test_a_beneficiarys_categories_are_sorted_ignoring_capitals(database):
    create_categories(database, [{"name": name, "description": name} for name in ["Bananas", "apples"]])
    [fruit] = import_beneficiaries(database, [{"name": "Fruit", "bank_names": ["FRUIT"], "categories": ["Bananas", "apples"]}])
    assert fruit["categories"] == ["apples", "Bananas"]


def test_payees_with_as_many_payments_are_ordered_by_amount_then_name(categorized):
    add_account(categorized, "main", "NL00TEST0000000001", "J. Doe")
    for party, cents in [("Able", -100), ("Beta", -500), ("Alpha", -500)]:
        add_transaction(categorized, "main", "2026-03-01", cents, party)
    assert [payee["name"] for payee in uncategorized_expenditures(categorized)["payees"]] == ["Alpha", "Beta", "Able"]


def test_at_most_three_descriptions_are_given_latest_first_without_repeats(categorized):
    add_account(categorized, "main", "NL00TEST0000000001", "J. Doe")
    for day, description in [("01", "oldest"), ("02", "older"), ("03", "repeated"), ("04", "newer"), ("05", "repeated")]:
        pay_to(categorized, f"2026-03-{day}", -100, "Kiosk", description=description)
    [kiosk] = uncategorized_expenditures(categorized)["payees"]
    assert kiosk["descriptions"] == ["repeated", "newer", "older"]


@pytest.fixture
def kiosk(spending):
    pay_to(spending, "2026-03-01", -100, "KIOSK 2")
    [beneficiary] = import_beneficiaries(spending, [{"name": "Kiosk", "bank_names": ["KIOSK 1"], "categories": ["Groceries"]}])
    return beneficiary


def test_an_update_replaces_only_the_given_lists(spending, kiosk):
    [updated] = update_beneficiaries(spending, [{"id": kiosk["id"], "bank_names": ["KIOSK 2"], "categories": ["Transport", "Groceries"]}])
    assert updated == {**kiosk, "bank_names": ["kiosk 2"], "categories": ["Groceries", "Transport"], "pattern_matches": {}}
    assert beneficiary_finder(spending)("KIOSK 1", None, "") is None


def test_a_pattern_covers_changing_names_and_reports_them(spending, kiosk):
    [updated] = update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": ["KIOSK *"]}])
    assert updated["pattern_matches"] == {"kiosk *": ["kiosk 1", "kiosk 2"]}
    assert beneficiary_finder(spending)("Kiosk 777", None, "") == kiosk["id"]
    assert beneficiary_finder(spending)("My Kiosk 777", None, "") is None


def test_patterns_a_beneficiary_already_has_are_reported_and_not_checked_again(spending, kiosk):
    update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": ["KIOSK *"]}])
    spending.execute("DELETE FROM transactions WHERE counterparty = 'KIOSK 2'")
    [updated] = update_beneficiaries(spending, [{"id": kiosk["id"], "name": "Newsstand"}])
    assert updated["pattern_matches"] == {"kiosk *": ["kiosk 1"]}
    [resent] = update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": ["kiosk *"]}])
    assert resent["patterns"] == ["kiosk *"]


def test_pattern_matches_list_only_the_names_the_beneficiary_wins(spending, kiosk):
    for name in ("KIOSK NORTH 1", "KIOSK NORTH 2"):
        pay_to(spending, "2026-03-02", -100, name)
    [north, single] = import_beneficiaries(
        spending,
        [
            {"name": "Kiosk North", "bank_names": ["NORTH"], "categories": ["Groceries"]},
            {"name": "Single", "bank_names": ["KIOSK 2"], "categories": ["Groceries"]},
        ],
    )
    update_beneficiaries(spending, [{"id": north["id"], "patterns": ["KIOSK NORTH *"]}])
    [updated] = update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": ["KIOSK *"]}])
    assert updated["pattern_matches"] == {"kiosk *": ["kiosk 1"]}


def test_a_run_of_stars_counts_as_one(spending, kiosk):
    [updated] = update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": ["KIOSK ***"]}])
    assert updated["patterns"] == ["kiosk *"]
    assert updated["pattern_matches"] == {"kiosk *": ["kiosk 1", "kiosk 2"]}


@pytest.mark.parametrize("pattern", ["*", "k*", "KIOSK 1", "WEBSHOP*", " "])
def test_patterns_that_are_too_broad_or_not_needed_are_refused(spending, kiosk, pattern):
    with pytest.raises(ValueError, match=r"beneficiaries\[0\]"):
        update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": [pattern]}])


def test_payments_without_a_name_are_never_claimed_by_a_pattern(spending, kiosk):
    for name in ("Known Shop", "Snowboard Shop", None):
        pay_to(spending, "2026-03-02", -100, name)
    [updated] = update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": ["*now*"]}])
    assert updated["pattern_matches"] == {"*now*": ["known shop", "snowboard shop"]}
    assert uncategorized_expenditures(spending)["payments_without_name"] == 1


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
    assert find("KIOSK NORTH 9", None, "") == single["id"]
    assert find("KIOSK NORTH 5", None, "") == north["id"]
    assert find("KIOSK 5", "NL00TEST0000000088", "") == kiosk["id"]


def test_equally_long_patterns_go_to_the_lowest_id(spending, kiosk):
    for name in ("KIOSK 1 WEST", "KIOSK 2 WEST"):
        pay_to(spending, "2026-03-02", -100, name)
    [west] = import_beneficiaries(spending, [{"name": "West", "bank_names": ["WEST"], "categories": ["Groceries"]}])
    update_beneficiaries(spending, [{"id": west["id"], "patterns": ["* WEST"]}, {"id": kiosk["id"], "patterns": ["KIOSK*"]}])
    assert beneficiary_finder(spending)("KIOSK 3 WEST", None, "") == kiosk["id"]


def test_everything_but_the_star_is_literal(spending, kiosk):
    for name in ("PAY *CAFE [1]", "PAY *CAFE [2]"):
        pay_to(spending, "2026-03-02", -100, name)
    update_beneficiaries(spending, [{"id": kiosk["id"], "patterns": ["PAY *CAFE [*]"]}])
    find = beneficiary_finder(spending)
    assert find("PAY *CAFE [3]", None, "") == kiosk["id"]
    assert find("PAY *CAFE 3", None, "") is None


def test_a_name_can_move_between_beneficiaries_in_one_call(spending, kiosk):
    [other] = import_beneficiaries(spending, [{"name": "Other", "bank_names": ["OTHER"], "categories": ["Groceries"]}])
    update_beneficiaries(spending, [{"id": other["id"], "bank_names": ["OTHER", "KIOSK 1"]}, {"id": kiosk["id"], "bank_names": ["KIOSK 2"]}])
    assert beneficiary_finder(spending)("KIOSK 1", None, "") == other["id"]


@pytest.mark.parametrize("name", ["Kiosk", "KIOSK"])
def test_a_beneficiary_may_be_sent_its_own_name(spending, kiosk, name):
    [updated] = update_beneficiaries(spending, [{"id": kiosk["id"], "name": name}])
    assert updated["name"] == name


@pytest.mark.parametrize(
    "changes",
    [
        {"id": 999},
        {"id": "1"},
        {"id": True},
        {},
        {"bank_names": []},
        {"categories": []},
        {"categories": ["Travel"]},
        {"names": ["KIOSK 2"]},
        {"bank_names": "KIOSK 2"},
        {"name": "Other"},
        {"name": "renamed"},
        {"bank_names": ["OTHER"]},
    ],
)
def test_a_refused_update_saves_nothing(spending, kiosk, changes):
    [other] = import_beneficiaries(spending, [{"name": "Other", "bank_names": ["OTHER"], "categories": ["Groceries"]}])
    before = search_beneficiaries(spending, "o")
    with pytest.raises(ValueError, match=r"beneficiaries\[1\]"):
        update_beneficiaries(spending, [{"id": other["id"], "name": "Renamed"}, {"id": kiosk["id"], **changes}])
    assert [beneficiary["name"] for beneficiary in before] == ["Kiosk", "Other"]
    assert search_beneficiaries(spending, "o") == before


def test_a_beneficiary_is_updated_once_per_call(spending, kiosk):
    with pytest.raises(ValueError, match=r"beneficiaries\[1\].*beneficiaries\[0\]"):
        update_beneficiaries(spending, [{"id": kiosk["id"], "name": "First"}, {"id": kiosk["id"], "name": "Second"}])


@pytest.mark.parametrize("refused", [[], None, {"id": 1}, ["Kiosk"]])
def test_updates_must_be_a_list_of_objects(spending, refused):
    with pytest.raises(ValueError, match="beneficiaries"):
        update_beneficiaries(spending, refused)


def test_an_account_reports_the_other_payees_it_claims(spending):
    pay_to(spending, "2026-03-01", -100, "BAKERY", "NL00TEST0000000050")
    pay_to(spending, "2026-03-01", -100, None, "NL00TEST0000000050")
    [bakery] = import_beneficiaries(
        spending,
        [{"name": "Bakery", "bank_names": ["bakery"], "accounts": ["NL00TEST0000000050", "NL00TEST0000000070"], "categories": ["Groceries"]}],
    )
    claimed = {"NL00TEST0000000050": ["kiosk 1", "webshop"], "NL00TEST0000000070": []}
    assert bakery["account_matches"] == claimed
    [updated] = update_beneficiaries(spending, [{"id": bakery["id"], "name": "Baker"}])
    assert (updated["account_matches"], updated["pattern_matches"]) == (claimed, {})


def test_a_payee_arriving_later_through_a_linked_account_shows_in_a_search(spending):
    import_beneficiaries(spending, [{"name": "Processor", "accounts": ["NL00TEST0000000090"], "categories": ["Groceries"]}])
    [before] = search_beneficiaries(spending, "processor")
    pay_to(spending, "2026-03-01", -100, "Later Shop", "NL00 TEST 0000 0000 90")
    [after] = search_beneficiaries(spending, "processor")
    assert before["account_matches"] == {"NL00TEST0000000090": []}
    assert after["account_matches"] == {"NL00TEST0000000090": ["later shop"]}
    assert "pattern_matches" not in after


def test_payees_another_beneficiary_wins_are_not_claimed_by_an_account(spending):
    [_, processor] = import_beneficiaries(
        spending,
        [
            {"name": "Kiosk", "bank_names": ["KIOSK 1"], "categories": ["Groceries"]},
            {"name": "Processor", "accounts": ["NL00TEST0000000050"], "categories": ["Groceries"]},
        ],
    )
    assert processor["account_matches"] == {"NL00TEST0000000050": ["webshop"]}


def test_payments_without_a_name_are_only_found_by_account(spending):
    [kiosk, parking] = import_beneficiaries(
        spending,
        [
            {"name": "Kiosk", "bank_names": ["KIOSK 1"], "categories": ["Groceries"]},
            {"name": "Parking", "accounts": ["NL00TEST0000000060"], "categories": ["Transport"]},
        ],
    )
    spending.execute("INSERT INTO beneficiary_identifiers (kind, value, beneficiary_id) VALUES ('name', 'unknown', ?)", (kiosk["id"],))
    find = beneficiary_finder(spending)
    assert find("unknown", None, "") is None
    assert find("unknown", "NL00TEST0000000060", "") == parking["id"]


@pytest.mark.parametrize("save", [import_beneficiaries, update_beneficiaries])
def test_unknown_is_refused_as_a_bank_name(spending, kiosk, save):
    entry = {"bank_names": ["Unknown"]}
    entry |= {"id": kiosk["id"]} if save is update_beneficiaries else {"name": "Nameless", "categories": ["Groceries"]}
    with pytest.raises(ValueError) as refusal:
        save(spending, [entry])
    assert str(refusal.value) == 'beneficiaries[0]: "unknown" is not a name; payments without a name can only be linked by account'
    assert search_beneficiaries(spending, "nown") == []


def test_joint_holders_with_short_names_do_not_hide_payees(categorized):
    add_account(categorized, "main", "NL00TEST0000000001", "J. Doe")
    add_account(categorized, "joint", "NL00TEST0000000002", "A. Li,B. Chen")
    for party in ["AliExpress", "A. Li", "B. CHEN"]:
        pay_to(categorized, "2026-03-01", -100, party)
    assert [payee["name"] for payee in uncategorized_expenditures(categorized)["payees"]] == ["AliExpress"]


@pytest.mark.parametrize("holders", ["A. Doe,J. Doe,", "A. Doe,Иван Петров"])
def test_a_holder_without_latin_letters_hides_nothing(categorized, holders):
    add_account(categorized, "main", "NL00TEST0000000001", "J. Doe")
    add_account(categorized, "joint", "NL00TEST0000000002", holders)
    for party in ["Kiosk", "Пекарня", "A. Doe"]:
        pay_to(categorized, "2026-03-01", -100, party)
    assert {payee["name"] for payee in uncategorized_expenditures(categorized)["payees"]} == {"Kiosk", "Пекарня"}


def test_search_looks_in_accounts_only_for_text_with_a_digit(categorized):
    import_beneficiaries(categorized, [MARKET])
    assert search_beneficiaries(categorized, "TEST") == []


def test_renaming_to_a_taken_name_in_an_update_gives_no_import_advice(spending, kiosk):
    [other] = import_beneficiaries(spending, [{"name": "Other", "bank_names": ["OTHER"], "categories": ["Groceries"]}])
    with pytest.raises(ValueError) as refusal:
        update_beneficiaries(spending, [{"id": other["id"], "categories": ["Transport"]}, {"id": kiosk["id"], "name": "other"}])
    assert str(refusal.value) == f"beneficiaries[1]: Other already exists (id {other['id']})"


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
