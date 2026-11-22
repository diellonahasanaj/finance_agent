import test from "node:test";
import assert from "node:assert/strict";
import { getApiErrorMessage } from "../src/utils/apiErrors.js";

test("API errors handle validation arrays and message objects safely", () => {
  assert.equal(getApiErrorMessage({ response: { data: { detail: [{ msg: "Amount must be positive" }] } } }, "Failed"), "Amount must be positive");
  assert.equal(getApiErrorMessage({ response: { data: { detail: { message: "Not found" } } } }, "Failed"), "Not found");
  assert.equal(getApiErrorMessage({}, "Failed"), "Failed");
});
