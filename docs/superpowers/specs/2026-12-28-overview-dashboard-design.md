# Overview dashboard

Status: approved on 2026-12-28

## Why

The existing dashboard is about the future. This one shows where the user stands and where the
money goes, using the categories and beneficiaries. It has its own page, endpoint and
calculations; the existing dashboard and its forecast stay as they are.

## What it shows

Averages are per month over the last 12 full calendar months, or fewer when the bank history is
shorter. The running month is left out.

| Block | Rule |
|---|---|
| Net worth | Latest balances: cash (bank and savings accounts) plus investments |
| Average income | Money from payees that pay the user on balance, with the lowest and highest month |
| Last income | The same income in the last full month, per payee |
| Fixed costs | Active recurring payments spread per month, without investments, savings and card bills |
| Trading 212 growth | Return on the whole account over 12 months; deposits don't count as growth |
| Expenses per category | Payees that cost money on balance, so refunds are subtracted |
| Beneficiaries | The same payees by monthly cost, filtered on any of the chosen categories |
| Payments | Every payment to the selected beneficiary by date, over all time, 3 years, 1 year or 3 months |

- **Several categories:** a beneficiary counts fully in each of its categories, so a bar always
  equals the list filtered on it. Bars can add up to more than the total, which is shown.
- **Recurring or incidental:** an expense is recurring when it belongs to a detected series that is
  still active or has at least 3 payments, so an old price or a cancelled subscription stays
  recurring. Refunds lower a payee's incidental expenses first. The choice applies to the bars and
  the list; with both shown, the bars are stacked.
- **Not categorised:** payees without a beneficiary get their own bar and filter.
- **Own money:** transfers between own accounts, investments and payments to the household's own
  names aren't expenses.
- **Card imports:** a card bill counts only for what the imported purchases don't explain.
- **Growth without prices:** a holding without a recent price uses the price of the user's own
  nearest trade. The page then calls the growth an estimate.

## Parts

- `overview.py`: every calculation. Reuses the cleaned cash flows, recurring detection,
  beneficiary lookup and account balances, not the forecast model.
- `GET /api/overview`: the whole page in one answer. Filtering happens in the page.
- `GET /api/overview/payments?payee=ID`: one payee's full history, with an id from the overview.
- `dashboard/overview/`: the page at `/overview/`, sharing the theme and number formatting.
