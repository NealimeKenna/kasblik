import re

CARD = "card"
CASH = "cash"
DIRECT_DEBIT = "direct debit"
TRANSFER = "transfer"
OTHER = "other"
NEVER_RECURRING_KINDS = {CARD, CASH}
SHOP_MINIMUM_PAYMENTS = 3

CODE_KINDS = {
    "CWDL": CASH,
    "ATM": CASH,
    "CASH_WITHDRAWAL": CASH,
    "POSD": CARD,
    "CCRD": CARD,
    "DCRD": CARD,
    "MCRD": CARD,
    "CARD": CARD,
    "CARD_PAYMENT": CARD,
    "CARD_REFUND": CARD,
    "RDDT": DIRECT_DEBIT,
    "ESDD": DIRECT_DEBIT,
    "BBDD": DIRECT_DEBIT,
    "DIRECT_DEBIT": DIRECT_DEBIT,
    "ICDT": TRANSFER,
    "RCDT": TRANSFER,
    "ESCT": TRANSFER,
    "STDO": TRANSFER,
    "TRANSFER": TRANSFER,
    "TOPUP": TRANSFER,
    "EXCHANGE": TRANSFER,
    "FEE": OTHER,
}
DESCRIPTION_KINDS = [
    (CASH, ("geldautomaat", "storting", "atm", "cash", "geldautomat", "bargeld", "retrait", "cajero", "efectivo")),
    (CARD, ("betaalautomaat", "pinbetaling", "card", "pos", "kartenzahlung", "karte", "girocard", "carte", "tarjeta")),
    (DIRECT_DEBIT, ("incasso", "direct debit", "lastschrift", "prélèvement", "prelevement", "domiciliation", "adeudo", "recibo")),
    (TRANSFER, ("overschrijving", "online bankieren", "ideal", "verzamelbetaling", "transfer", "standing order",
                "überweisung", "ueberweisung", "gutschrift", "dauerauftrag", "virement", "transferencia")),
    (OTHER, ("diversen",)),
]
DESCRIPTION_PATTERNS = [(kind, re.compile(r"\b(?:" + "|".join(map(re.escape, words)) + r")\b", re.IGNORECASE)) for kind, words in DESCRIPTION_KINDS]


def payment_kind(bank_transaction_code):
    code = bank_transaction_code or {}
    parts = re.split(r"[^A-Za-z_]+", f"{code.get('code') or ''} {code.get('sub_code') or ''}".upper())
    code_kinds = [CODE_KINDS[part] for part in parts if part in CODE_KINDS]
    if code_kinds:
        return CASH if CASH in code_kinds else code_kinds[0]
    description = code.get("description") or ""
    return next((kind for kind, pattern in DESCRIPTION_PATTERNS if pattern.search(description)), None)
