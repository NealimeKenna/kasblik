import json
import os

import pytest

from kasblik import config


@pytest.fixture(autouse=True)
def config_files(tmp_path, monkeypatch):
    for name in ("BUDGET", "SETTINGS", "REPEATING", "PLANNED"):
        monkeypatch.setattr(config, name, str(tmp_path / f"{name.lower()}.json"))
    return tmp_path


def test_budget_is_cleaned_up_when_saved(config_files):
    config.save_budget({"start_month": "2026-12", "lines": [{"name": " Groceries ", "cents": "-45000", "match": [" Jumbo", "", "AH "]}]})
    saved = json.loads((config_files / "budget.json").read_text())
    assert saved == {
        "start_month": "2026-12",
        "lines": [{"name": "Groceries", "cents": -45000, "match": ["jumbo", "ah"], "from": None, "until": None, "by_card": False}],
    }


@pytest.mark.parametrize("budget", [
    {"start_month": "2026-13", "lines": []},
    {"start_month": None, "lines": [{"name": "Gym", "cents": -3500, "match": [], "until": "soon"}]},
    {"start_month": None, "lines": [{"name": "Gym", "cents": -3500, "match": [], "from": "2026-13"}]},
    {"start_month": None, "lines": [{"name": "Gym", "cents": -3500, "match": [], "from": "2027-05", "until": "2027-01"}]},
])
def test_budget_with_bad_month_is_refused(budget):
    with pytest.raises(ValueError):
        config.save_budget(budget)


def test_settings_keep_defaults_and_refuse_unknown_names():
    config.save_settings({"budget": False})
    assert config.load_settings() == {**config.DEFAULT_SETTINGS, "budget": False}
    with pytest.raises(ValueError, match="unknown setting"):
        config.save_settings({"budgett": True})


def test_planned_purchases_are_cleaned_up_when_saved(config_files):
    config.save_planned([{"name": " Kitchen ", "cents": "-1200000", "month": "2027-03", "until": "", "match": [" Keukenzaak", ""], "added": "2026-12-07"}])
    assert json.loads((config_files / "planned.json").read_text()) == [
        {"name": "Kitchen", "cents": -1200000, "month": "2027-03", "until": None, "match": ["keukenzaak"], "added": "2026-12-07", "is_paid": False}
    ]


@pytest.mark.parametrize("purchase", [
    {"name": "", "cents": -100, "month": "2027-03"},
    {"name": "Floor", "cents": 0, "month": "2027-03"},
    {"name": "Floor", "cents": -100, "month": "2027-13"},
    {"name": "Floor", "cents": -100},
    {"name": "Floor", "cents": -100, "month": "2027-05", "until": "2027-03"},
    {"name": "Floor", "cents": -100, "month": "2027-05", "added": "yesterday"},
])
def test_bad_planned_purchase_is_refused(purchase):
    with pytest.raises((KeyError, ValueError)):
        config.save_planned([purchase])


def test_repeating_payment_saved_and_removed():
    config.save_repeating("main:1", {"every": "2", "unit": "weeks", "until": ""})
    assert config.load_repeating() == {"main:1": {"every": 2, "unit": "weeks", "until": None}}
    config.save_repeating("main:1", None)
    assert config.load_repeating() == {}


@pytest.mark.parametrize("repeat", [
    {"every": 0, "unit": "months"},
    {"every": 100, "unit": "months"},
    {"every": 1, "unit": "days"},
    {"every": 1, "unit": "months", "until": "2026-02-30"},
])
def test_bad_repeat_is_refused(repeat):
    with pytest.raises(ValueError):
        config.save_repeating("main:1", repeat)


def test_private_files_and_their_folder_are_only_for_the_owner(tmp_path, monkeypatch):
    if os.name == "nt":
        pytest.skip("Windows keeps a user's folders private by default")
    path = tmp_path / "new-folder" / "config.json"
    config.write_private(str(path), "{}")
    assert (oct(path.parent.stat().st_mode & 0o777), oct(path.stat().st_mode & 0o777)) == ("0o700", "0o600")
