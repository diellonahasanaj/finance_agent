import test from "node:test";
import assert from "node:assert/strict";
import { formatCurrency, formatCurrencyText, getPreferredCurrency } from "../src/utils/currency.ts";

function setCurrency(value) {
  globalThis.window = { localStorage: { getItem: () => value } };
}

test("currency formatting follows the saved display preference without converting the amount", () => {
  setCurrency("EUR");
  assert.equal(getPreferredCurrency(), "EUR");
  assert.equal(formatCurrency(1234.5), new Intl.NumberFormat("en-US", { style: "currency", currency: "EUR" }).format(1234.5));
  assert.equal(formatCurrencyText("Spent $1,234.50"), `Spent ${formatCurrency(1234.5)}`);
});

test("missing or unsupported preferences safely default to USD", () => {
  setCurrency(null);
  assert.equal(getPreferredCurrency(), "USD");
  setCurrency("XYZ");
  assert.equal(getPreferredCurrency(), "USD");
  assert.equal(formatCurrency(12.5), "$12.50");
});
