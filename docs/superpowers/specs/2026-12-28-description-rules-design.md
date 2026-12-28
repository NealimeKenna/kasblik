# Beneficiaries recognised by a payment's description

Status: approved on 2026-12-28

Extends `2026-12-28-beneficiaries-and-categories-design.md`. What that document says still holds,
except where this one changes it.

## Why

Some payments go through a payment or ticket company. The bank then gives that company as the
payee and only names the real shop in the description. Linking the company's name to one shop
labels every other purchase through that company as that shop, without anyone noticing. The same
happens when one company name covers two things, such as a subscription and separate orders.

## Goals

- One payee name can lead to different beneficiaries, depending on the description.
- A purchase through a payment company that no rule covers stays in the uncategorized list.

## Not included

- Matching on the description without the payee name.
- Rules on amounts or dates, and labels on single payments.
- Any effect on the forecast or the budget.

## Approaches

1. **Payee name and description together (chosen).** A rule can only affect payments to the payee
   it names, so a mistake stays small. A shop that uses two payment companies needs two rules.
2. **Description only.** Fewer rules, but a payment request from a friend that mentions a
   restaurant would count as that restaurant.
3. **A label per payment.** Precise, but sync rewrites recent payments, and every new payment
   would need a label again.

## A rule

- A description rule has a `bank_name`, exactly as the bank gives the payee, and a `description`
  pattern. It belongs to one beneficiary; a beneficiary can have several.
- In the description `*` stands for any text and everything else is literal. The pattern covers
  the whole description, so text in the middle needs a `*` on both sides. Capitals, line breaks
  and extra spaces are ignored, as they are for names.
- The combination of `bank_name` and `description` is unique.
- Example: payee `PAYWELL` with description `*photo shop*` is the beneficiary Photo Shop.

## Matching

- The order becomes: description rule, exact name, name pattern, account.
- Rules go first so that an exact name can cover the rest: `PAYWELL` with `*order*` can be one
  beneficiary while all other payments to `PAYWELL` belong to another.
- If several rules for a payee match, the one with the most literal characters wins, then the
  beneficiary with the lowest id. Name patterns already work this way.
- The description becomes a required argument of the matching function. Code that forgets it
  then fails in the tests instead of showing a wrong label.

## Checks

- A new rule must match at least one payment already in the data. One is enough, unlike the two
  names a name pattern needs, because the rule is limited to one payee.
- The description needs at least three letters or digits, so `*` alone is refused.
- `unknown` can't be the `bank_name`, because it stands for a missing name.
- A rule the beneficiary already has isn't checked against the data again when it's sent back.
- Rules can be given on import, unlike name patterns. A shop that is only known through a payment
  company has no bank name of its own to start with.
- A beneficiary needs at least one bank name, account, name pattern or description rule.

## Tools

No new tools. In `import_beneficiaries` and `update_beneficiaries`:

- `description_rules` is a list of objects with `bank_name` and `description`. In an update it
  replaces the old list, like the other lists.
- The reply has `rule_matches`: for each rule, how many payments the beneficiary gets from it and
  up to three of their descriptions, newest first.

Also:

- `search_beneficiaries` returns `description_rules` and also searches in them.
- `pattern_matches` and `account_matches` leave out a payee whose payments all go to rules.
- The descriptions of the list, import and update tools tell the agent: if a payee is a payment
  company and the description names the shop, use a description rule and don't link the name.

## Storage

A new table `beneficiary_description_rules` with `bank_name`, `description` and
`beneficiary_id`; the first two together are the key. The existing identifiers table only accepts
its three kinds, and changing that would mean rebuilding it in every database. A new table is
simply added the next time Kasblik opens an existing database.

## Overview page

The overview page uses the matching function too. Its expenses pass each payment's description. Its
fixed costs are detected per payee name, so payments are first split by beneficiary; two
subscriptions through one payment company then show up separately, under their own names. Without
description rules its numbers don't change.

## After merging

Existing links from a payment company's name to one shop aren't converted. The agent replaces them
with rules through `update_beneficiaries`, when the user asks for it.

## Testing

- Tests come first and use made-up data: match order, rules on the same payee, spelling
  differences, missing descriptions, every refusal, moving a rule, saving everything or nothing,
  and opening an older database.
- One round through the MCP tools on the demo household.
