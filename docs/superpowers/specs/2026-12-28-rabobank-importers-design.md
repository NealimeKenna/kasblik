# Rabobank savings and credit card importers

Status: approved on 2026-12-28, with purchases replacing the bills and top-ups

## Why

Rabobank savings accounts and credit cards don't come in through the bank connection, only as
CSV downloads. Without them Kasblik misreads the current account: money moved to savings and
payments to the card look like spending.

## Goals

- Import both Rabobank formats from the dashboard and the command line, safely repeatable.
- Count each euro of card spending once, under the shop where it was spent.
- Never count moving money to or from savings as spending or income.
- Include savings in cash: net worth, the balance chart and the forecast balance.

## Not included

- Other Rabobank formats, and savings goals or interest forecasts.
- Changes to how ING cards are counted. Their numbers stay the same.

## Approaches for the card

1. **Purchases replace the payments to the card (proposed).** Purchases, refunds and currency
   surcharges count on their own date and under their own name. The monthly bill and top-ups
   become transfers to the user's own card. Spending is visible per shop and can match budget
   lines. The forecast has to handle purchases that aren't billed yet.
2. **Payments to the card stay the spending.** This is how Kasblik treats ING. Nothing counts
   twice, but all card spending stays a single "credit card" amount, and purchases only show up
   through budget lines marked "paid by credit card".

## Approach for savings

Chosen by the user: savings are part of cash, and the balance is updated between exports.
The alternative, net worth only, was simpler but only as recent as the last export.

## Card behaviour

- Rabobank's card payments are recognised in the synced data by their bank codes: one for the
  monthly bill, one for top-ups. The codes live in `banks.py` with the other bank quirks.
- A payment that matches a repayment in the card file (same amount, booked there up to 3 days
  later) is a transfer and doesn't count. Others still count as spending, because their
  purchases aren't known: from before the file, or for a card that isn't imported.
- A payment made after the file ends counts only for the part that the unpaid purchases in the
  file don't explain. Nothing counts twice while waiting for the next export.
- In the card file, settlements of the previous statement and top-ups are skipped. Other
  credits are refunds and lower the spending.
- Purchases that aren't billed yet are taken off the forecast balance at the next bill.

## Savings behaviour

- The import creates the account from the file's IBAN, with source `savings`, so sync never
  tries to fetch it.
- Once the account is known, transfers to and from it are the user's own and don't count.
  Interest counts as income.
- The balance is the file's last balance plus later transfers seen in the connected accounts.
  Interest after the file's last day arrives with the next export.
- The balance chart starts where the connected accounts' history starts, as it does now.

## Importing

- A new `importers/rabobank.py` with two `Importer` entries.
- Transactions are identified by Rabobank's own sequence number or reference, so overlapping
  exports don't create duplicates.
- Files that aren't UTF-8 are read as Windows-1252, in the dashboard and on the command line.
- The dashboard's import list, the README and the accounts overview mention both formats.

## Testing

- Tests come first and use made-up rows: both formats, repeated and overlapping imports,
  encoding, refunds, bills, top-ups, a bill after the file ends, savings transfers in both
  directions, interest, and the balance between exports.
- The demo household and the existing ING tests must give the same numbers as before.
- Both files are tried on a copy of the user's database first. Checks: savings balances add up
  row by row, card purchases match card payments, and no transfer counts as spending.
- The real database is backed up and imported into only after the user agrees.
