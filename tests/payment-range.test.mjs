import assert from "node:assert/strict";
import { test } from "node:test";

import { amountTicks, inRange, monthTicks, rangeStart } from "../src/kasblik/dashboard/overview/payment-range.js";

test("a range goes back whole months but not before the history", () => {
  assert.equal(rangeStart("2020-01-01", "2026-05-31", null), "2020-01-01");
  assert.equal(rangeStart("2020-01-01", "2026-05-31", 3), "2026-02-28");
  assert.equal(rangeStart("2020-01-01", "2026-05-31", 12), "2025-05-31");
  assert.equal(rangeStart("2025-01-01", "2026-05-31", 36), "2025-01-01");
});

test("payments on the first day of the range are included", () => {
  assert.deepEqual(inRange([{ date: "2026-01-01" }, { date: "2026-01-02" }], "2026-01-02"), [{ date: "2026-01-02" }]);
});

test("amount ticks are round and cover payments and refunds", () => {
  assert.deepEqual(amountTicks(0, 9500, 4), [0, 5000, 10000]);
  assert.deepEqual(amountTicks(-1200, 3000, 5), [-2000, -1000, 0, 1000, 2000, 3000]);
});

test("month ticks fit the available room", () => {
  assert.deepEqual(monthTicks("2026-02-15", "2026-05-15", 5), ["2026-03-01", "2026-04-01", "2026-05-01"]);
  assert.deepEqual(monthTicks("2024-02-15", "2026-05-15", 3), ["2025-01-01", "2026-01-01"]);
});
