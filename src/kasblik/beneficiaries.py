import re

from kasblik.cash_flows import TRADING212_DEPOSIT, UNKNOWN_PARTY, load_card_flows, load_cash_flows
from kasblik.model import household_keys, name_key

CATEGORY_NAME_MAX_LENGTH = 30
UNCATEGORIZED_MAX_LIMIT = 100
DESCRIPTIONS_PER_PAYEE = 3
PATTERN_MINIMUM_CHARACTERS = 3
PATTERN_MINIMUM_NAMES = 2
NAMELESS_PARTIES = ("", UNKNOWN_PARTY)
IMPORT_FIELDS = {"name", "bank_names", "accounts", "description_rules", "categories"}
UPDATE_FIELDS = {"id", "name", "bank_names", "accounts", "patterns", "description_rules", "categories"}
IDENTIFIER_FIELDS = {"name": "bank_names", "account": "accounts", "pattern": "patterns"}


def checked_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty text")
    return " ".join(value.split())


def create_categories(database, categories):
    if not isinstance(categories, list) or not categories:
        raise ValueError("categories must be a non-empty list")
    with database:
        taken_names = {category["name"].lower() for category in list_categories(database)}
        for index, category in enumerate(categories):
            label = f"categories[{index}]"
            if not isinstance(category, dict) or set(category) != {"name", "description"}:
                raise ValueError(f"{label} must have a name and a description, and nothing else")
            name = checked_text(category["name"], f"{label} name")
            description = checked_text(category["description"], f"{label} description")
            if len(name) > CATEGORY_NAME_MAX_LENGTH:
                raise ValueError(f"{label} name must be at most {CATEGORY_NAME_MAX_LENGTH} characters")
            if name.lower() in taken_names:
                raise ValueError(f"{label}: category {name} already exists")
            database.execute("INSERT INTO categories (name, description) VALUES (?, ?)", (name, description))
            taken_names.add(name.lower())
    return list_categories(database)


def list_categories(database):
    categories = database.execute(
        "SELECT name, description, "
        "(SELECT COUNT(*) FROM beneficiary_categories WHERE category_name = categories.name) AS beneficiaries "
        "FROM categories"
    )
    return sorted((dict(category) for category in categories), key=lambda category: category["name"].lower())


def normalized_name(name):
    return " ".join(name.split()).lower()


def normalized_account(account):
    return "".join(account.split()).upper()


def normalized_pattern(pattern):
    return re.sub(r"\*+", "*", normalized_name(pattern))


def pattern_expression(pattern):
    return re.compile(".*".join(map(re.escape, pattern.split("*"))))


def names_matching(pattern, names):
    return sorted(filter(pattern_expression(pattern).fullmatch, names))


def refuse_missing_name(label, bank_name):
    if bank_name in NAMELESS_PARTIES:
        raise ValueError(f'{label}: "{bank_name}" is not a name; payments without a name can only be linked by account')


def refuse_repeat_within_batch(label, kind, value, owner_id, batch_ids):
    if owner_id in batch_ids:
        raise ValueError(f'{label}: {kind} "{value}" is already used by beneficiaries[{batch_ids.index(owner_id)}]')


def checked_name(database, value, label, batch_ids, own_id=None):
    name = checked_text(value, f"{label} name")
    for beneficiary in database.execute("SELECT id, name FROM beneficiaries"):
        if beneficiary["id"] != own_id and normalized_name(beneficiary["name"]) == normalized_name(name):
            refuse_repeat_within_batch(label, "name", name, beneficiary["id"], batch_ids)
            advice = "; use update_beneficiaries to change it" if own_id is None else ""
            raise ValueError(f"{label}: {beneficiary['name']} already exists (id {beneficiary['id']}){advice}")
    return name


def checked_identifiers(values, label, normalized):
    if not isinstance(values, list):
        raise ValueError(f"{label} must be a list")
    return sorted({normalized(checked_text(value, f"{label} entry")) for value in values})


def checked_rules(values, label):
    if not isinstance(values, list):
        raise ValueError(f"{label} must be a list")
    rules = set()
    for value in values:
        if not isinstance(value, dict) or set(value) != {"bank_name", "description"}:
            raise ValueError(f"{label} entries need a bank_name and a description, and nothing else")
        bank_name = normalized_name(checked_text(value["bank_name"], f"{label} bank_name"))
        description = normalized_pattern(checked_text(value["description"], f"{label} description"))
        refuse_missing_name(label, bank_name)
        if sum(map(str.isalnum, description)) < PATTERN_MINIMUM_CHARACTERS:
            raise ValueError(f'{label}: description "{description}" needs at least {PATTERN_MINIMUM_CHARACTERS} letters or digits')
        rules.add((bank_name, description))
    return [{"bank_name": bank_name, "description": description} for bank_name, description in sorted(rules)]


def rule_payments(rule, payments):
    expression = pattern_expression(rule["description"])
    return [
        payment
        for payment in payments
        if normalized_name(payment["party"]) == rule["bank_name"] and expression.fullmatch(normalized_name(payment["description"]))
    ]


def refuse_rules_without_payments(rules, payments, label):
    for rule in rules:
        if not rule_payments(rule, payments):
            raise ValueError(
                f'{label}: description "{rule["description"]}" matches no payment to "{rule["bank_name"]}"; '
                "put * around text that is only part of the description"
            )


def checked_categories(database, values, label):
    if not isinstance(values, list) or not values:
        raise ValueError(f"{label} needs a list with at least one category")
    spellings = {category["name"].lower(): category["name"] for category in list_categories(database)}
    chosen = set()
    for value in values:
        name = checked_text(value, f"{label} entry")
        if name.lower() not in spellings:
            raise ValueError(f"{label}: category {name} does not exist; add it with create_categories first")
        chosen.add(spellings[name.lower()])
    return sorted(chosen)


def add_identifiers(database, beneficiary_id, kind, values, label, batch_ids):
    for value in values:
        if kind == "name":
            refuse_missing_name(label, value)
        owner = database.execute(
            "SELECT id, name FROM beneficiaries JOIN beneficiary_identifiers ON beneficiary_id = id "
            "WHERE kind = ? AND value = ?",
            (kind, value),
        ).fetchone()
        if owner:
            refuse_repeat_within_batch(label, kind, value, owner["id"], batch_ids)
            raise ValueError(f'{label}: {kind} "{value}" already belongs to {owner["name"]} (id {owner["id"]})')
        database.execute(
            "INSERT INTO beneficiary_identifiers (kind, value, beneficiary_id) VALUES (?, ?, ?)",
            (kind, value, beneficiary_id),
        )


def add_rules(database, beneficiary_id, rules, label, batch_ids):
    for rule in rules:
        owner = database.execute(
            "SELECT id, name FROM beneficiaries JOIN beneficiary_description_rules ON beneficiary_id = id "
            "WHERE bank_name = :bank_name AND description = :description",
            rule,
        ).fetchone()
        if owner:
            refuse_repeat_within_batch(label, "description", rule["description"], owner["id"], batch_ids)
            raise ValueError(
                f'{label}: description "{rule["description"]}" for "{rule["bank_name"]}" already belongs to {owner["name"]} (id {owner["id"]})'
            )
        database.execute(
            "INSERT INTO beneficiary_description_rules (bank_name, description, beneficiary_id) VALUES (?, ?, ?)",
            (rule["bank_name"], rule["description"], beneficiary_id),
        )


def read_beneficiaries(database):
    beneficiaries = {
        row["id"]: {**dict(row), **{field: [] for field in IDENTIFIER_FIELDS.values()}, "description_rules": [], "categories": []}
        for row in database.execute("SELECT id, name FROM beneficiaries")
    }
    for row in database.execute("SELECT beneficiary_id, kind, value FROM beneficiary_identifiers ORDER BY value"):
        beneficiaries[row["beneficiary_id"]][IDENTIFIER_FIELDS[row["kind"]]].append(row["value"])
    for row in database.execute("SELECT * FROM beneficiary_description_rules ORDER BY bank_name, description"):
        beneficiaries[row["beneficiary_id"]]["description_rules"].append({"bank_name": row["bank_name"], "description": row["description"]})
    linked_categories = database.execute("SELECT beneficiary_id, category_name FROM beneficiary_categories")
    for row in sorted(linked_categories, key=lambda row: row["category_name"].lower()):
        beneficiaries[row["beneficiary_id"]]["categories"].append(row["category_name"])
    return beneficiaries


def payee_names_per_account(payments):
    names = {}
    for payment in payments:
        payee_name = normalized_name(payment["party"])
        if payee_name not in NAMELESS_PARTIES and payment["counterparty_account"]:
            names.setdefault(normalized_account(payment["counterparty_account"]), set()).add(payee_name)
    return names


def with_account_matches(database, beneficiaries, payments):
    find = beneficiary_finder(database)
    return [
        {
            **beneficiary,
            "account_matches": {
                account: sorted(
                    {
                        normalized_name(payment["party"])
                        for payment in payments
                        if normalized_account(payment["counterparty_account"] or "") == account
                        and normalized_name(payment["party"]) not in NAMELESS_PARTIES
                        and find(payment["party"], None, payment["description"]) != beneficiary["id"]
                        and find(payment["party"], account, payment["description"]) == beneficiary["id"]
                    }
                )
                for account in beneficiary["accounts"]
            },
        }
        for beneficiary in beneficiaries
    ]


def with_rule_matches(beneficiaries, payments, find):
    newest_first = sorted(payments, key=lambda payment: payment["date"], reverse=True)
    matched = []
    for beneficiary in beneficiaries:
        rule_matches = []
        for rule in beneficiary["description_rules"]:
            descriptions = [
                payment["description"]
                for payment in rule_payments(rule, newest_first)
                if find(payment["party"], payment["counterparty_account"], payment["description"]) == beneficiary["id"]
            ]
            examples = list(dict.fromkeys(descriptions))[:DESCRIPTIONS_PER_PAYEE]
            rule_matches.append({**rule, "payments": len(descriptions), "examples": examples})
        matched.append({**beneficiary, "rule_matches": rule_matches})
    return matched


def import_beneficiaries(database, beneficiaries):
    if not isinstance(beneficiaries, list) or not beneficiaries:
        raise ValueError("beneficiaries must be a non-empty list")
    imported_ids = []
    payments = expenditures(database)
    with database:
        for index, beneficiary in enumerate(beneficiaries):
            label = f"beneficiaries[{index}]"
            if not isinstance(beneficiary, dict):
                raise ValueError(f"{label} must be an object")
            if "patterns" in beneficiary:
                raise ValueError(f"{label}: patterns can't be imported; add them with update_beneficiaries")
            unknown_fields = set(beneficiary) - IMPORT_FIELDS
            if unknown_fields:
                raise ValueError(f"{label} has unknown fields: {', '.join(sorted(map(str, unknown_fields)))}")
            name = checked_name(database, beneficiary.get("name"), label, imported_ids)
            bank_names = checked_identifiers(beneficiary.get("bank_names", []), f"{label} bank_names", normalized_name)
            accounts = checked_identifiers(beneficiary.get("accounts", []), f"{label} accounts", normalized_account)
            rules = checked_rules(beneficiary.get("description_rules", []), f"{label} description_rules")
            categories = checked_categories(database, beneficiary.get("categories"), f"{label} categories")
            if not bank_names and not accounts and not rules:
                raise ValueError(f"{label} needs at least one bank name, account or description rule")
            refuse_rules_without_payments(rules, payments, label)
            beneficiary_id = database.execute("INSERT INTO beneficiaries (name) VALUES (?)", (name,)).lastrowid
            add_identifiers(database, beneficiary_id, "name", bank_names, label, imported_ids)
            add_identifiers(database, beneficiary_id, "account", accounts, label, imported_ids)
            add_rules(database, beneficiary_id, rules, label, imported_ids)
            database.executemany(
                "INSERT INTO beneficiary_categories (beneficiary_id, category_name) VALUES (?, ?)",
                [(beneficiary_id, category) for category in categories],
            )
            imported_ids.append(beneficiary_id)
    saved = read_beneficiaries(database)
    imported = with_rule_matches([saved[beneficiary_id] for beneficiary_id in imported_ids], payments, beneficiary_finder(database))
    return with_account_matches(database, imported, payments)


def update_beneficiaries(database, beneficiaries):
    if not isinstance(beneficiaries, list) or not beneficiaries:
        raise ValueError("beneficiaries must be a non-empty list")
    with database:
        stored = read_beneficiaries(database)
        updated_ids = []
        updates = []
        for index, beneficiary in enumerate(beneficiaries):
            label = f"beneficiaries[{index}]"
            if not isinstance(beneficiary, dict):
                raise ValueError(f"{label} must be an object")
            unknown_fields = set(beneficiary) - UPDATE_FIELDS
            if unknown_fields:
                raise ValueError(f"{label} has unknown fields: {', '.join(sorted(map(str, unknown_fields)))}")
            beneficiary_id = beneficiary.get("id")
            if type(beneficiary_id) is not int or beneficiary_id not in stored:
                raise ValueError(f"{label} needs the id of a beneficiary; find it with search_beneficiaries")
            if beneficiary_id in updated_ids:
                raise ValueError(f"{label}: id {beneficiary_id} is already updated by beneficiaries[{updated_ids.index(beneficiary_id)}]")
            if set(beneficiary) == {"id"}:
                raise ValueError(f"{label} has nothing to change")
            changes = {}
            if "name" in beneficiary:
                changes["name"] = checked_name(database, beneficiary["name"], label, [], beneficiary_id)
            for kind, field in IDENTIFIER_FIELDS.items():
                if field in beneficiary:
                    normalized = {"name": normalized_name, "account": normalized_account, "pattern": normalized_pattern}[kind]
                    changes[field] = checked_identifiers(beneficiary[field], f"{label} {field}", normalized)
            if "description_rules" in beneficiary:
                changes["description_rules"] = checked_rules(beneficiary["description_rules"], f"{label} description_rules")
            if "categories" in beneficiary:
                changes["categories"] = checked_categories(database, beneficiary["categories"], f"{label} categories")
            if not any({**stored[beneficiary_id], **changes}[field] for field in [*IDENTIFIER_FIELDS.values(), "description_rules"]):
                raise ValueError(f"{label} needs at least one bank name, account, pattern or description rule")
            updated_ids.append(beneficiary_id)
            updates.append((label, beneficiary_id, changes))
        payments = expenditures(database)
        payee_names = {normalized_name(payment["party"]) for payment in payments} - set(NAMELESS_PARTIES)
        for _, beneficiary_id, changes in updates:
            for kind, field in IDENTIFIER_FIELDS.items():
                if field in changes:
                    database.execute(
                        "DELETE FROM beneficiary_identifiers WHERE beneficiary_id = ? AND kind = ?", (beneficiary_id, kind)
                    )
            if "description_rules" in changes:
                database.execute("DELETE FROM beneficiary_description_rules WHERE beneficiary_id = ?", (beneficiary_id,))
        for label, beneficiary_id, changes in updates:
            if "name" in changes:
                name = checked_name(database, changes["name"], label, updated_ids, beneficiary_id)
                database.execute("UPDATE beneficiaries SET name = ? WHERE id = ?", (name, beneficiary_id))
            for pattern in changes.get("patterns", []):
                if pattern in stored[beneficiary_id]["patterns"]:
                    continue
                if "*" not in pattern:
                    raise ValueError(f'{label}: pattern "{pattern}" has no *; put an exact name in bank_names')
                if sum(map(str.isalnum, pattern)) < PATTERN_MINIMUM_CHARACTERS:
                    raise ValueError(f'{label}: pattern "{pattern}" needs at least {PATTERN_MINIMUM_CHARACTERS} letters or digits')
                if len(names_matching(pattern, payee_names)) < PATTERN_MINIMUM_NAMES:
                    raise ValueError(
                        f'{label}: pattern "{pattern}" must cover at least {PATTERN_MINIMUM_NAMES} payee names; '
                        "put a single name in bank_names"
                    )
            for kind, field in IDENTIFIER_FIELDS.items():
                add_identifiers(database, beneficiary_id, kind, changes.get(field, []), label, [])
            rules = changes.get("description_rules", [])
            refuse_rules_without_payments([rule for rule in rules if rule not in stored[beneficiary_id]["description_rules"]], payments, label)
            add_rules(database, beneficiary_id, rules, label, [])
            if "categories" in changes:
                database.execute("DELETE FROM beneficiary_categories WHERE beneficiary_id = ?", (beneficiary_id,))
                database.executemany(
                    "INSERT INTO beneficiary_categories (beneficiary_id, category_name) VALUES (?, ?)",
                    [(beneficiary_id, category) for category in changes["categories"]],
                )
    saved = read_beneficiaries(database)
    find = beneficiary_finder(database)
    updated = [
        {
            **saved[beneficiary_id],
            "pattern_matches": {
                pattern: names_matching(
                    pattern,
                    {
                        normalized_name(payment["party"])
                        for payment in payments
                        if find(payment["party"], None, payment["description"]) == beneficiary_id
                    },
                )
                for pattern in saved[beneficiary_id]["patterns"]
            },
        }
        for beneficiary_id in updated_ids
    ]
    return with_account_matches(database, with_rule_matches(updated, payments, find), payments)


def search_beneficiaries(database, text):
    text = checked_text(text, "text")
    matches = [
        beneficiary
        for beneficiary in read_beneficiaries(database).values()
        if any(
            normalized_name(text) in normalized_name(name)
            for name in [
                beneficiary["name"],
                *beneficiary["bank_names"],
                *beneficiary["patterns"],
                *(value for rule in beneficiary["description_rules"] for value in rule.values()),
            ]
        )
        or any(map(str.isdigit, text)) and any(normalized_account(text) in account for account in beneficiary["accounts"])
    ]
    matches.sort(key=lambda beneficiary: beneficiary["name"].lower())
    return with_account_matches(database, matches, expenditures(database))


def beneficiary_finder(database):
    owners = {
        (row["kind"], row["value"]): row["beneficiary_id"]
        for row in database.execute("SELECT kind, value, beneficiary_id FROM beneficiary_identifiers")
    }

    patterns = sorted(
        ((value, beneficiary_id) for (kind, value), beneficiary_id in owners.items() if kind == "pattern"),
        key=lambda item: (item[0].count("*") - len(item[0]), item[1]),
    )
    expressions = [(pattern_expression(pattern), beneficiary_id) for pattern, beneficiary_id in patterns]
    rules = {}
    for row in sorted(
        database.execute("SELECT bank_name, description, beneficiary_id FROM beneficiary_description_rules"),
        key=lambda row: (row["description"].count("*") - len(row["description"]), row["beneficiary_id"]),
    ):
        rules.setdefault(row["bank_name"], []).append((pattern_expression(row["description"]), row["beneficiary_id"]))

    def find(party, account, description):
        payee_name = normalized_name(party)
        found = None
        if payee_name not in NAMELESS_PARTIES:
            payment_text = normalized_name(description)
            found = (
                next((beneficiary_id for expression, beneficiary_id in rules.get(payee_name, ()) if expression.fullmatch(payment_text)), None)
                or owners.get(("name", payee_name))
                or next((beneficiary_id for expression, beneficiary_id in expressions if expression.fullmatch(payee_name)), None)
            )
        if found is None and account:
            return owners.get(("account", normalized_account(account)))
        return found

    return find


def expenditures(database):
    household = household_keys(database) - {""}
    return [
        cash_flow
        for cash_flow in [*load_cash_flows(database), *load_card_flows(database)]
        if cash_flow["cents"] < 0 and cash_flow["party"] != TRADING212_DEPOSIT and name_key(cash_flow["party"]) not in household
    ]


def uncategorized_expenditures(database, limit=10):
    if type(limit) is not int or not 1 <= limit <= UNCATEGORIZED_MAX_LIMIT:
        raise ValueError(f"limit must be a whole number from 1 to {UNCATEGORIZED_MAX_LIMIT}")
    find = beneficiary_finder(database)
    payments = expenditures(database)
    names_per_account = payee_names_per_account(payments)
    payments_per_payee = {}
    payments_without_name = 0
    for payment in sorted(payments, key=lambda payment: payment["date"], reverse=True):
        payee_name = normalized_name(payment["party"])
        if find(payment["party"], payment["counterparty_account"], payment["description"]) is not None:
            continue
        if payee_name not in NAMELESS_PARTIES:
            payments_per_payee.setdefault(payee_name, []).append(payment)
        else:
            payments_without_name += 1
    payees = []
    for payee_name, payments in sorted(
        payments_per_payee.items(),
        key=lambda item: (-len(item[1]), sum(payment["cents"] for payment in item[1]), item[0]),
    ):
        accounts = {normalized_account(payment["counterparty_account"]) for payment in payments if payment["counterparty_account"]}
        descriptions = dict.fromkeys(payment["description"] for payment in payments if payment["description"])
        payees.append(
            {
                "name": payments[0]["party"],
                "payments": len(payments),
                "total_cents": sum(payment["cents"] for payment in payments),
                "first_date": payments[-1]["date"].isoformat(),
                "last_date": payments[0]["date"].isoformat(),
                "descriptions": list(descriptions)[:DESCRIPTIONS_PER_PAYEE],
                "accounts": [
                    {"account": account, "other_payee_names": len(names_per_account[account] - {payee_name})}
                    for account in sorted(accounts)
                ],
            }
        )
    return {"payees": payees[:limit], "remaining": len(payees[limit:]), "payments_without_name": payments_without_name}
