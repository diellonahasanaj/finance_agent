import test from "node:test";
import assert from "node:assert/strict";

import {
  monthlySummaryErrorMessage,
  toMonthlySummaryView,
} from "../src/utils/monthlySummary.js";

test("monthly summary maps API values to matching monthly display fields", () => {
  assert.deepEqual(
    toMonthlySummaryView({
      totalIncome: 4200,
      totalExpenses: 2750.5,
      savingsRate: 34.5,
      categoryBreakdown: { Food: 800 },
      budgetViolations: [{ category: "Food" }, { category: "Housing" }],
      recommendations: [],
    }),
    {
      totalIncome: 4200,
      totalExpenses: 2750.5,
      savingsRate: 34.5,
      budgetAlertCount: 2,
      hasActivity: true,
    },
  );
});

test("an empty monthly response displays real zero totals and no activity", () => {
  assert.deepEqual(
    toMonthlySummaryView({
      totalIncome: 0,
      totalExpenses: 0,
      savingsRate: 0,
      categoryBreakdown: {},
      budgetViolations: [],
      recommendations: [],
    }),
    {
      totalIncome: 0,
      totalExpenses: 0,
      savingsRate: 0,
      budgetAlertCount: 0,
      hasActivity: false,
    },
  );
});

test("missing optional fields remain unavailable instead of becoming zero", () => {
  assert.deepEqual(toMonthlySummaryView({ totalIncome: 100, totalExpenses: 60 }), {
    totalIncome: 100,
    totalExpenses: 60,
    savingsRate: null,
    budgetAlertCount: null,
    hasActivity: true,
  });
  assert.equal(toMonthlySummaryView({}).totalIncome, null);
});

test("API failures retain useful errors instead of becoming an empty summary", () => {
  assert.equal(
    monthlySummaryErrorMessage({ response: { data: { detail: "Summary storage unavailable" } } }),
    "Summary storage unavailable",
  );
  assert.equal(monthlySummaryErrorMessage(new Error("Network Error")), "Network Error");
  assert.equal(monthlySummaryErrorMessage({}), "Unable to load this month's financial summary.");
});
