import test from "node:test";
import assert from "node:assert/strict";
import { stripTokenFromUrl } from "../src/utils/resetToken.js";

test("verification token is extracted and removed from the address bar without losing other URL state", () => {
  const calls = [];
  const history = { state: { router: "state" }, replaceState: (...args) => calls.push(args) };
  const token = stripTokenFromUrl("https://finance.example/verify-email?campaign=mail&token=opaque-token#continue", history);

  assert.equal(token, "opaque-token");
  assert.equal(calls[0][0], history.state);
  assert.equal(calls[0][2], "/verify-email?campaign=mail#continue");
});
