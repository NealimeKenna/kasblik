import assert from "node:assert/strict";
import { test } from "node:test";

import { formatMoney, formatPlainMoney, parseMoney } from "../dashboard/lib/format.js";

test("parseMoney reads Dutch and plain amounts", () => {
  const amounts = {
    "12,50": 1250,
    "€ 1.234,56": 123456,
    "-45": -4500,
    "1.250": 125000,
    "12.5": 1250,
    "0,07": 7,
  };
  for (const [text, cents] of Object.entries(amounts)) {
    assert.equal(parseMoney(text), cents, text);
  }
});

test("parseMoney refuses text that is not an amount", () => {
  for (const text of ["", "€", "abc", "12,5,0"]) {
    assert.throws(() => parseMoney(text), /is not an amount/, text);
  }
});

test("formatted amounts read back to the same cents", () => {
  for (const cents of [0, 7, 1250, -123456, 98765432]) {
    assert.equal(parseMoney(formatMoney(cents)), cents);
    assert.equal(parseMoney(formatPlainMoney(cents)), cents);
  }
});
