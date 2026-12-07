import json
import os
from datetime import date
from pathlib import Path

HOME_OVERRIDE = os.environ.get("KASBLIK_HOME")
CONFIG_DIR = os.path.join(HOME_OVERRIDE, "config") if HOME_OVERRIDE else os.path.expanduser("~/.config/kasblik")
CONFIG = os.path.join(CONFIG_DIR, "config.json")
BUDGET = os.path.join(CONFIG_DIR, "budget.json")
SETTINGS = os.path.join(CONFIG_DIR, "settings.json")
ONE_TIME = os.path.join(CONFIG_DIR, "one_time.json")
REPEATING = os.path.join(CONFIG_DIR, "repeating.json")
PLANNED = os.path.join(CONFIG_DIR, "planned.json")
DATABASE = os.path.join(HOME_OVERRIDE, "data", "finance.db") if HOME_OVERRIDE else os.path.expanduser("~/.local/share/kasblik/finance.db")
LAST_SYNC = os.path.join(os.path.dirname(DATABASE), "last_sync")
DEFAULT_SETTINGS = {
    "budget": True,
    "varying_bills": True,
    "one_offs": True,
    "planned": True,
    "extra_pay": True,
    "trading212_deposits": True,
    "trading212_growth": True,
    "likely_ranges": True,
}
REPEAT_UNITS = ("weeks", "months", "years")
REPEAT_MAXIMUM = 99


def load_config():
    try:
        with open(CONFIG, encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return {}


def write_private(path, text):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    temporary_path = path + ".tmp"
    with open(os.open(temporary_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as file:
        file.write(text)
    os.replace(temporary_path, path)


def save_config(updates):
    write_private(CONFIG, json.dumps({**load_config(), **updates}, indent=2))


def is_set_up(config):
    application_id = config.get("enable_banking_application_id")
    return bool(application_id) and Path(CONFIG_DIR, application_id + ".pem").exists()


def load_budget():
    try:
        with open(BUDGET, encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return {"start_month": None, "lines": []}


def save_budget(budget):
    if budget["start_month"] is not None:
        date.fromisoformat(budget["start_month"] + "-01")
    lines = [
        {
            "name": str(line["name"]).strip(),
            "cents": int(line["cents"]),
            "match": [str(word).strip().lower() for word in line["match"] if str(word).strip()],
            "from": line.get("from") or None,
            "until": line.get("until") or None,
            "by_card": bool(line.get("by_card")),
        }
        for line in budget["lines"]
    ]
    for line in lines:
        for month in (line["from"], line["until"]):
            if month is not None:
                date.fromisoformat(month + "-01")
        if line["from"] and line["until"] and line["from"] > line["until"]:
            raise ValueError(f"{line['name']} starts after it ends")
    temporary_path = BUDGET + ".tmp"
    with open(os.open(temporary_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as file:
        json.dump({"start_month": budget["start_month"], "lines": lines}, file, indent=2, ensure_ascii=False)
    os.replace(temporary_path, BUDGET)


def load_planned():
    try:
        with open(PLANNED, encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return []


def save_planned(purchases):
    cleaned = [
        {
            "name": str(purchase["name"]).strip(),
            "cents": int(purchase["cents"]),
            "month": purchase["month"],
            "until": purchase.get("until") or None,
            "match": [str(word).strip().lower() for word in purchase.get("match", []) if str(word).strip()],
            "added": purchase.get("added") or date.today().isoformat(),
            "is_paid": bool(purchase.get("is_paid")),
        }
        for purchase in purchases
    ]
    for purchase in cleaned:
        if not purchase["name"] or not purchase["cents"]:
            raise ValueError("every planned purchase needs a name and an amount")
        date.fromisoformat(purchase["month"] + "-01")
        if purchase["until"]:
            date.fromisoformat(purchase["until"] + "-01")
        date.fromisoformat(purchase["added"])
        if purchase["until"] and purchase["month"] > purchase["until"]:
            raise ValueError(f"{purchase['name']} is spread until before its first month")
    write_private(PLANNED, json.dumps(cleaned, indent=2, ensure_ascii=False))


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as file:
            return {**DEFAULT_SETTINGS, **json.load(file)}
    except FileNotFoundError:
        return dict(DEFAULT_SETTINGS)


def save_settings(settings):
    unknown = set(settings) - set(DEFAULT_SETTINGS)
    if unknown:
        raise ValueError(f"unknown setting(s): {', '.join(sorted(unknown))}")
    merged = {**load_settings(), **{name: bool(value) for name, value in settings.items()}}
    temporary_path = SETTINGS + ".tmp"
    with open(temporary_path, "w", encoding="utf-8") as file:
        json.dump(merged, file, indent=2)
    os.replace(temporary_path, SETTINGS)


def load_marked(path):
    try:
        with open(path, encoding="utf-8") as file:
            return set(json.load(file))
    except FileNotFoundError:
        return set()


def save_marked(path, cash_flow_id, is_marked):
    marked = load_marked(path)
    if is_marked:
        marked.add(str(cash_flow_id))
    else:
        marked.discard(str(cash_flow_id))
    temporary_path = path + ".tmp"
    with open(temporary_path, "w", encoding="utf-8") as file:
        json.dump(sorted(marked), file, indent=2)
    os.replace(temporary_path, path)


def load_repeating():
    try:
        with open(REPEATING, encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return {}


def save_repeating(cash_flow_id, repeat):
    repeating = load_repeating()
    if repeat is None:
        repeating.pop(str(cash_flow_id), None)
    else:
        every, unit, until = int(repeat["every"]), repeat["unit"], repeat.get("until") or None
        if not 1 <= every <= REPEAT_MAXIMUM or unit not in REPEAT_UNITS:
            raise ValueError(f"repeat every 1 to {REPEAT_MAXIMUM} {', '.join(REPEAT_UNITS)}")
        if until is not None:
            date.fromisoformat(until)
        repeating[str(cash_flow_id)] = {"every": every, "unit": unit, "until": until}
    temporary_path = REPEATING + ".tmp"
    with open(temporary_path, "w", encoding="utf-8") as file:
        json.dump(repeating, file, indent=2, sort_keys=True)
    os.replace(temporary_path, REPEATING)
