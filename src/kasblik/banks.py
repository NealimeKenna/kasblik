import re

TESTED_BANKS = ("ING", "Revolut")
DESCRIPTION_NOISE = {
    "ING": re.compile(r"\s(?:\d{1,2} [a-z]{3} t/m|Periode|ZIE REKENINGOVERZICHT|Valutadatum)\b.*", re.IGNORECASE | re.DOTALL),
}

CARD_BILL = "bill"
CARD_TOP_UP = "top-up"
CARD_PAYMENT_CODES = {"Rabobank": {("74", "cc"): CARD_BILL, ("75", "cc"): CARD_TOP_UP}}


def card_payment_code(bank, bank_transaction_code):
    code = bank_transaction_code or {}
    return CARD_PAYMENT_CODES.get(bank, {}).get((code.get("code"), code.get("sub_code")))


def clean_description(bank, description):
    noise = DESCRIPTION_NOISE.get(bank)
    return noise.sub("", description).strip() if noise else description.strip()
