import re

TESTED_BANKS = ("ING", "Revolut")
DESCRIPTION_NOISE = {
    "ING": re.compile(r"\s(?:\d{1,2} [a-z]{3} t/m|Periode|ZIE REKENINGOVERZICHT|Valutadatum)\b.*", re.IGNORECASE | re.DOTALL),
}


def clean_description(bank, description):
    noise = DESCRIPTION_NOISE.get(bank)
    return noise.sub("", description).strip() if noise else description.strip()
