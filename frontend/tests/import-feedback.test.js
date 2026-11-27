import test from "node:test";
import assert from "node:assert/strict";

import { importErrorMessage, importSuccessSummary } from "../src/utils/importFeedback.js";

test("import success summary reports actual imported and duplicate counts", () => {
  assert.equal(
    importSuccessSummary("expenses", { success: true, imported_count: 4, duplicate_count: 2 }),
    "EXPENSES: imported 4 record(s); skipped 2 duplicate(s).",
  );
});

test("validation response displays safe record-level errors", () => {
  assert.equal(
    importErrorMessage({
      response: {
        data: {
          message: "One or more records failed validation.",
          errors: [{ record: 3, message: "amount must be greater than zero" }],
        },
      },
    }),
    "One or more records failed validation.\nRecord 3: amount must be greater than zero",
  );
});

test("network failures produce a useful message and false success is rejected", () => {
  assert.equal(importErrorMessage(new Error("Network Error")), "Network Error");
  assert.throws(
    () => importSuccessSummary("income", { success: false, message: "No records imported" }),
    /No records imported/,
  );
});
