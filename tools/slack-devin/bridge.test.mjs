import test from "node:test";
import assert from "node:assert/strict";
import {
  parseDotEnv,
  isAllowedByARule,
  resolveAllowedUsersConfig,
  shouldHandleSlackEvent,
  replaceMentions,
  buildDevinPrompt,
  buildDevinArgs,
  splitSlackMessage,
} from "./bridge.mjs";

test("parseDotEnv parses quoted values and comments", () => {
  const parsed = parseDotEnv(`
# comment
DEVIN_SLACK_BOT_TOKEN="xoxb-123"
export DEVIN_MODEL='opus'
EMPTY=
`);
  assert.equal(parsed.DEVIN_SLACK_BOT_TOKEN, "xoxb-123");
  assert.equal(parsed.DEVIN_MODEL, "opus");
  assert.equal(parsed.EMPTY, "");
});

test("resolveAllowedUsersConfig keeps channelSpec empty when unset (fail closed)", () => {
  const res = resolveAllowedUsersConfig({ env: {}, fileEnv: {} });
  assert.deepEqual(res.overrideUsers, []);
  assert.equal(res.channelSpec, "");
});

test("resolveAllowedUsersConfig reads override and shared channel key", () => {
  const res = resolveAllowedUsersConfig({
    env: {
      DEVIN_SLACK_ALLOWED_USERS: "U1, U2",
      AGENT_SLACK_ALLOWED_CHANNEL: "auto",
    },
  });
  assert.deepEqual(res.overrideUsers, ["U1", "U2"]);
  assert.equal(res.channelSpec, "auto");
});

test("isAllowedByARule allows bots/admins/owners and blocks self/deleted/slackbot", () => {
  assert.equal(isAllowedByARule({ id: "U1", is_owner: true }, "USELF"), true);
  assert.equal(isAllowedByARule({ id: "U2", is_bot: true }, "USELF"), true);
  assert.equal(isAllowedByARule({ id: "U3" }, "USELF"), false);
  assert.equal(isAllowedByARule({ id: "USELF", is_bot: true }, "USELF"), false);
  assert.equal(isAllowedByARule({ id: "USLACKBOT", is_bot: true }, "USELF"), false);
  assert.equal(isAllowedByARule({ id: "U4", is_admin: true, deleted: true }, "USELF"), false);
});

test("shouldHandleSlackEvent enforces mention, IM, self filter, and allowlist", () => {
  const allow = new Set(["U_OK"]);
  assert.equal(
    shouldHandleSlackEvent(
      { type: "app_mention", user: "U_OK", channel: "C1", ts: "1.0", text: "<@USELF> hi" },
      "USELF",
      "BSELF",
      allow
    ),
    true
  );
  assert.equal(
    shouldHandleSlackEvent(
      { type: "message", user: "U_OK", channel: "C1", ts: "1.1", text: "no mention" },
      "USELF",
      "BSELF",
      allow
    ),
    false
  );
  assert.equal(
    shouldHandleSlackEvent(
      { type: "message", channel_type: "im", user: "U_NO", channel: "D1", ts: "1.2", text: "hi" },
      "USELF",
      "BSELF",
      allow
    ),
    false
  );
});

test("replaceMentions handles underscore IDs", () => {
  const out = replaceMentions("hi <@U01_ABC> and <@U02DEF>", (id) => `name_${id}`);
  assert.equal(out, "hi @name_U01_ABC and @name_U02DEF");
});

test("buildDevinPrompt formats header, context, and current message", () => {
  const prompt = buildDevinPrompt({
    channelId: "C1",
    threadTs: "10.0",
    currentTs: "11.0",
    currentSender: "silent",
    currentText: "<@U_BOT> 테스트",
    channelMessages: [{ ts: "9.0", user: "U1", text: "이전 글" }],
    threadMessages: [{ ts: "10.0", user: "U2", text: "스레드 시작" }],
    resolveName: (id) => ({ U_BOT: "Devin_Bot", U1: "Muse_Bot", U2: "Pickle_Bot" }[id] || id),
  });
  assert.match(prompt, /You are Devin_Bot/);
  assert.match(prompt, /Muse_Bot: 이전 글/);
  assert.match(prompt, /Pickle_Bot: 스레드 시작/);
  assert.match(prompt, /@Devin_Bot 테스트/);
});

test("buildDevinArgs uses --prompt-file and --respect-workspace-trust false", () => {
  const args = buildDevinArgs({
    promptFile: "C:/tmp/prompt.txt",
    model: "opus",
    permissionMode: "accept-edits",
    respectWorkspaceTrust: false,
    cloud: false,
  });
  assert.deepEqual(args, [
    "-p",
    "--prompt-file",
    "C:/tmp/prompt.txt",
    "--model",
    "opus",
    "--permission-mode",
    "accept-edits",
    "--respect-workspace-trust",
    "false",
  ]);
});

test("splitSlackMessage splits cleanly under limit", () => {
  const chunks = splitSlackMessage("a\n".repeat(3000), 1000);
  assert.ok(chunks.length > 1);
  assert.ok(chunks.every((c) => c.length <= 1000));
});
