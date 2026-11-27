import test from "node:test";
import assert from "node:assert/strict";
import { stripResetTokenFromUrl } from "../src/utils/resetToken.js";

test("reset token is removed from the current history URL immediately", () => {
  const state = { navigationKey: "current-entry" };
  const calls = [];
  const history = {
    state,
    replaceState(...args) {
      calls.push(args);
    },
  };

  const token = stripResetTokenFromUrl(
    "https://finance.example/reset-password?campaign=mail&token=one-time-value#form",
    history
  );

  assert.equal(token, "one-time-value");
  assert.equal(calls.length, 1);
  assert.equal(calls[0][0], state);
  assert.equal(calls[0][1], "");
  assert.equal(calls[0][2], "/reset-password?campaign=mail#form");
  assert.equal(calls[0][2].includes("one-time-value"), false);
});

test("URL without a reset token is left unchanged", () => {
  let replaced = false;
  const history = {
    state: null,
    replaceState() {
      replaced = true;
    },
  };

  assert.equal(
    stripResetTokenFromUrl("https://finance.example/reset-password?campaign=mail", history),
    null
  );
  assert.equal(replaced, false);
});
