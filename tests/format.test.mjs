import assert from "node:assert/strict";
import { test } from "node:test";

import { formatCompactMoney, formatMoney, formatPlainMoney, parseMoney, setRegion } from "../finance_forecast/dashboard/lib/format.js";

const REGIONS = [
  { locale: "nl-NL", currency: "EUR" },
  { locale: "de-DE", currency: "EUR" },
  { locale: "en-GB", currency: "GBP" },
  { locale: "fr-FR", currency: "EUR" },
  { locale: "sv-SE", currency: "SEK" },
  { locale: "de-CH", currency: "CHF" },
];

test("parseMoney reads amounts the way people type them in their locale", () => {
  const amounts = {
    "nl-NL": { "12,50": 1250, "€ 1.234,56": 123456, "-45": -4500, "1.250": 125000, "12.5": 1250, "0,07": 7 },
    "de-DE": { "1.234,56 €": 123456, "12,5": 1250, "1.250": 125000 },
    "en-GB": { "£1,234.56": 123456, "12.50": 1250, "1,250": 125000, "12,5": 1250 },
    "fr-FR": { "1 234,56 €": 123456, "1 234,56": 123456, "12.5": 1250 },
    "sv-SE": { "−1 234,56 kr": -123456 },
    "de-CH": { "CHF 1'234.50": 123450, "1’234.50": 123450 },
  };
  for (const [locale, examples] of Object.entries(amounts)) {
    setRegion(REGIONS.find((region) => region.locale === locale));
    for (const [text, cents] of Object.entries(examples)) {
      assert.equal(parseMoney(text), cents, `${locale} ${text}`);
    }
  }
});

test("parseMoney refuses text that is not an amount", () => {
  setRegion(REGIONS[0]);
  for (const text of ["", "€", "abc", "12,5,0", "-"]) {
    assert.throws(() => parseMoney(text), /is not an amount/, text);
  }
});

test("formatted amounts read back to the same cents in every region", () => {
  for (const region of REGIONS) {
    setRegion(region);
    for (const cents of [0, 7, 1250, -123456, 98765432]) {
      assert.equal(parseMoney(formatMoney(cents)), cents, `${region.locale} ${formatMoney(cents)}`);
      assert.equal(parseMoney(formatPlainMoney(cents)), cents, `${region.locale} ${formatPlainMoney(cents)}`);
    }
  }
});

test("Dutch amounts look the same as before regions existed", () => {
  setRegion(REGIONS[0]);
  assert.deepEqual([formatMoney(123456), formatCompactMoney(95000), formatCompactMoney(1234500)], ["€\u00a01.234,56", "€\u00a0950", "€\u00a012,3K"]);
});
