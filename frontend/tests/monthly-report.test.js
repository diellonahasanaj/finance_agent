import test from "node:test";
import assert from "node:assert/strict";
import { budgetsForMonth, recordsForMonth } from "../src/utils/monthlyReport.js";

test("monthly report filters income and expense records by full calendar year and month", () => {
  const records = [
    { date: "2025-01-18", amount: 100 },
    { date: "2026-01-02", amount: 200 },
    { date: "2026-01-31T21:15:00Z", amount: 300 },
    { date: "2026-02-01", amount: 400 },
    { date: null, amount: 500 },
  ];
  assert.deepEqual(recordsForMonth(records, "2026-01").map((record) => record.amount), [200, 300]);
  assert.deepEqual(recordsForMonth([], "2026-01"), []);
});

test("monthly report compares expenses only with budgets for the selected month", () => {
  const budgets = [
    { month: "2026-01", category: "Food", limit: 300 },
    { month: "2025-12", category: "Food", limit: 800 },
    { category: "Food", limit: 900 },
  ];
  assert.deepEqual(budgetsForMonth(budgets, "2026-01"), [budgets[0]]);
});
