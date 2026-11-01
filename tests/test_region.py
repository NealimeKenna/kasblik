import pytest

from finance_forecast.model import name_key
from finance_forecast.region import region


@pytest.fixture
def with_ibans(database):
    for number, iban in enumerate(("DE00TEST1", "DE00TEST2", "NL00TEST3", None)):
        database.execute("INSERT INTO accounts (id, source, bank, iban) VALUES (?, 'enable_banking', 'Test Bank', ?)", (f"a{number}", iban))
    return database


def test_country_from_config_sets_locale_and_currency(database):
    assert region({"country": "SE"}, database) == {"country": "SE", "locale": "sv-SE", "currency": "SEK"}


def test_country_from_most_common_iban(with_ibans):
    assert region({}, with_ibans) == {"country": "DE", "locale": "de-DE", "currency": "EUR"}


def test_locale_and_currency_can_be_set_separately(with_ibans):
    assert region({"locale": "en-IE", "currency": "GBP"}, with_ibans) == {"country": "DE", "locale": "en-IE", "currency": "GBP"}


def test_no_country_before_setup(database):
    assert region({"country": "XX"}, database) == {"country": None, "locale": None, "currency": None}


@pytest.mark.parametrize("holder, party", [
    ("J. Doe", "Dhr. J. Doe"),
    ("J. Doe", "MR J DOE"),
    ("J. Doe", "Herr J. Doe"),
    ("J. Doe", "Mme J. Doe"),
    ("J. Doe", "Sig.ra J. Doe"),
])
def test_name_titles_are_ignored_in_any_language(holder, party):
    assert name_key(party) == name_key(holder)
