import test from "node:test";
import assert from "node:assert/strict";
import { createTransactionRequest, isValidTransactionAmount, isValidTransactionDate, transactionTypeFromRoute } from "../src/utils/transactions.js";

test("income route state selects income while absent or invalid state defaults to expense", () => {
  assert.equal(transactionTypeFromRoute({ type: "income" }), "income");
  assert.equal(transactionTypeFromRoute(undefined), "expense");
  assert.equal(transactionTypeFromRoute({ type: "unexpected" }), "expense");
});

test("transaction request uses the matching endpoint and schema payload", () => {
  assert.deepEqual(createTransactionRequest("income", { amount: "25.50", date: "2026-05-01", source: "Freelance" }), {
    endpoint: "/finance/income", payload: { amount: 25.5, date: "2026-05-01", source: "Freelance" },
  });
  assert.deepEqual(createTransactionRequest("expense", { amount: "12", date: "2026-05-01", category: "Food", description: "Lunch" }), {
    endpoint: "/finance/expense", payload: { amount: 12, date: "2026-05-01", category: "Food", description: "Lunch" },
  });
});

test("transaction validation rejects nonpositive amounts and invalid calendar dates", () => {
  assert.equal(isValidTransactionAmount("1.25"), true);
  for (const amount of ["", "0", "-1", "abc", "Infinity"]) assert.equal(isValidTransactionAmount(amount), false);
  assert.equal(isValidTransactionDate("2024-02-29"), true);
  for (const date of ["2025-02-29", "2026-13-01", "2026-1-01", ""]) assert.equal(isValidTransactionDate(date), false);
});
