import test from "node:test";
import assert from "node:assert/strict";
import { parseEnvFile, shouldUpdateEntry } from "./manage-ddns.mjs";

test("parseEnvFile parses key=value and ignores comments", () => {
  const env = parseEnvFile(`
# comment
DUCKDNS_TOKEN="abc-123"
FREEDNS_URL='https://freedns.afraid.org/dynamic/update.php?xyz'
`);
  assert.equal(env.DUCKDNS_TOKEN, "abc-123");
  assert.equal(env.FREEDNS_URL, "https://freedns.afraid.org/dynamic/update.php?xyz");
});

test("shouldUpdateEntry only updates sdk-managed entries", () => {
  assert.equal(shouldUpdateEntry({ updater: "sdk" }), true);
  assert.equal(shouldUpdateEntry({ updater: "router" }), false);
  assert.equal(shouldUpdateEntry({ updater: "nas" }), false);
});
