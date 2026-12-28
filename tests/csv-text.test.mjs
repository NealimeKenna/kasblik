import assert from "node:assert/strict";
import { test } from "node:test";
import { decodeCsv } from "../src/kasblik/dashboard/lib/csv-text.js";

test("reads UTF-8 and falls back to Windows-1252", () => {
  assert.equal(decodeCsv(new TextEncoder().encode("Zoë €")), "Zoë €");
  assert.equal(decodeCsv(Uint8Array.from([0x5a, 0x6f, 0xeb, 0x20, 0x80])), "Zoë €");
});
