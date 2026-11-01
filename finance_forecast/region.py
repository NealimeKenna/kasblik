from collections import Counter

REGIONS = {
    "AT": ("de-AT", "EUR"),
    "BE": ("nl-BE", "EUR"),
    "BG": ("bg-BG", "EUR"),
    "CY": ("el-CY", "EUR"),
    "CZ": ("cs-CZ", "CZK"),
    "DE": ("de-DE", "EUR"),
    "DK": ("da-DK", "DKK"),
    "EE": ("et-EE", "EUR"),
    "ES": ("es-ES", "EUR"),
    "FI": ("fi-FI", "EUR"),
    "FR": ("fr-FR", "EUR"),
    "GB": ("en-GB", "GBP"),
    "GR": ("el-GR", "EUR"),
    "HR": ("hr-HR", "EUR"),
    "HU": ("hu-HU", "HUF"),
    "IE": ("en-IE", "EUR"),
    "IS": ("is-IS", "ISK"),
    "IT": ("it-IT", "EUR"),
    "LI": ("de-LI", "CHF"),
    "LT": ("lt-LT", "EUR"),
    "LU": ("fr-LU", "EUR"),
    "LV": ("lv-LV", "EUR"),
    "MT": ("en-MT", "EUR"),
    "NL": ("nl-NL", "EUR"),
    "NO": ("nb-NO", "NOK"),
    "PL": ("pl-PL", "PLN"),
    "PT": ("pt-PT", "EUR"),
    "RO": ("ro-RO", "RON"),
    "SE": ("sv-SE", "SEK"),
    "SI": ("sl-SI", "EUR"),
    "SK": ("sk-SK", "EUR"),
}


def country_of(config, database):
    if config.get("country") in REGIONS:
        return config["country"]
    iban_countries = Counter(row[0][:2].upper() for row in database.execute("SELECT iban FROM accounts WHERE iban IS NOT NULL"))
    return next((country for country, _ in iban_countries.most_common() if country in REGIONS), None)


def region(config, database):
    country = country_of(config, database)
    locale, currency = REGIONS.get(country, (None, None))
    return {"country": country, "locale": config.get("locale") or locale, "currency": config.get("currency") or currency}
