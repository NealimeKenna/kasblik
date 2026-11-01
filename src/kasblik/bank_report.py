import json
from collections import Counter

from kasblik.payment_kinds import payment_kind

RARE_BELOW = 3
SHOWN_LENGTH = 40


def describe_code(code):
    parts = [
        f'{name} "{str(value)[:SHOWN_LENGTH]}"'
        for name, value in (("code", code.get("code")), ("sub_code", code.get("sub_code")), ("description", code.get("description")))
        if value
    ]
    return ", ".join(parts) or "no payment type"


def bank_codes_report(database):
    groups = {}
    for row in database.execute(
        "SELECT a.bank, a.iban, t.raw FROM transactions t JOIN accounts a ON a.id = t.account_id WHERE a.source = 'enable_banking'"
    ):
        transaction = json.loads(row["raw"])
        origin = f"a CSV import ({transaction['source']})" if "source" in transaction else "the bank connection"
        group = groups.setdefault((row["bank"], origin), {"countries": Counter(), "fields": Counter(), "codes": Counter()})
        group["countries"][(row["iban"] or "??")[:2].upper()] += 1
        if origin == "the bank connection":
            group["fields"].update(key for key, value in transaction.items() if value not in (None, "", [], {}))
        group["codes"][json.dumps(transaction.get("bank_transaction_code") or {}, sort_keys=True)] += 1

    lines = ["Payment types per bank, for a bank report. No amounts, names or account numbers; check it before posting."]
    for (bank, origin), group in sorted(groups.items()):
        country = group["countries"].most_common(1)[0][0]
        lines += ["", f"{bank} ({country}), from {origin}: {sum(group['codes'].values())} transactions"]
        if group["fields"]:
            lines.append(f"  fields: {', '.join(field for field, _ in group['fields'].most_common())}")
        frequent = [(code, count) for code, count in group["codes"].most_common() if count >= RARE_BELOW]
        for code, count in frequent:
            bank_transaction_code = json.loads(code)
            lines.append(f"  {count:>6}  {describe_code(bank_transaction_code)} -> {payment_kind(bank_transaction_code) or 'not recognised'}")
        rare = len(group["codes"]) - len(frequent)
        if rare:
            lines.append(f"  ({rare} payment type(s) seen fewer than {RARE_BELOW} times left out)")
    if not groups:
        lines += ["", "No bank transactions yet: connect a bank and sync first."]
    return "\n".join(lines)
