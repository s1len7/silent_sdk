import test from "node:test";
import assert from "node:assert/strict";
import {
  parseDotEnv,
  isAllowedByARule,
  resolveAllowedUsersConfig,
  shouldHandleSlackEvent,
  extractDuckChatApiResponse,
  extractDuckChatCliResponse,
  buildDuckChatPrompt,
  splitSlackMessage,
} from "./bridge.mjs";

test("parseDotEnv parses quoted and unquoted keys", () => {
  const env = parseDotEnv(`
# comment
DUCKCHAT_SLACK_BOT_TOKEN="xoxb-123"
export DUCKCHAT_SLACK_APP_TOKEN='xapp-456'
DUCKCHAT_MODE=api
`);
  assert.equal(env.DUCKCHAT_SLACK_BOT_TOKEN, "xoxb-123");
  assert.equal(env.DUCKCHAT_SLACK_APP_TOKEN, "xapp-456");
  assert.equal(env.DUCKCHAT_MODE, "api");
});

test("resolveAllowedUsersConfig reads AGENT_SLACK_ALLOWED_CHANNEL and override", () => {
  const cfg = resolveAllowedUsersConfig({
    env: {},
    fileEnv: {
      AGENT_SLACK_ALLOWED_CHANNEL: "auto",
      DUCKCHAT_SLACK_ALLOWED_USERS: "U1, U2",
    },
  });
  assert.equal(cfg.channelSpec, "auto");
  assert.deepEqual(cfg.overrideUsers, ["U1", "U2"]);
});

test("resolveAllowedUsersConfig returns empty channelSpec when unset (no implicit auto)", () => {
  const cfg = resolveAllowedUsersConfig({ env: {}, fileEnv: {} });
  assert.equal(cfg.channelSpec, "");
  assert.deepEqual(cfg.overrideUsers, []);
});

test("shouldHandleSlackEvent enforces mention-only in channels, allows DM, and checks allowedUsers", () => {
  const selfUser = "U_DUCK";
  const selfBot = "B_DUCK";
  const allowed = new Set(["U_OWNER"]);

  assert.equal(
    shouldHandleSlackEvent(
      { type: "message", channel: "C1", ts: "1.1", user: "U_OWNER", text: "hi" },
      selfUser,
      selfBot,
      allowed
    ),
    false
  );
  assert.equal(
    shouldHandleSlackEvent(
      { type: "app_mention", channel: "C1", ts: "1.2", user: "U_GUEST", text: "<@U_DUCK> hi" },
      selfUser,
      selfBot,
      allowed
    ),
    false
  );
  assert.equal(
    shouldHandleSlackEvent(
      { type: "app_mention", channel: "C1", ts: "1.3", user: "U_OWNER", text: "<@U_DUCK> hi" },
      selfUser,
      selfBot,
      allowed
    ),
    true
  );
  assert.equal(
    shouldHandleSlackEvent(
      { type: "message", channel: "D1", channel_type: "im", ts: "1.4", user: "U_OWNER", text: "dm" },
      selfUser,
      selfBot,
      allowed
    ),
    true
  );
});

test("isAllowedByARule admits bots and owners/admins only", () => {
  assert.equal(isAllowedByARule({ id: "U1", is_owner: true }, "UBOT"), true);
  assert.equal(isAllowedByARule({ id: "U2", is_admin: true }, "UBOT"), true);
  assert.equal(isAllowedByARule({ id: "U3", is_bot: true }, "UBOT"), true);
  assert.equal(isAllowedByARule({ id: "U4", is_bot: false }, "UBOT"), false);
  assert.equal(isAllowedByARule({ id: "UBOT", is_bot: true }, "UBOT"), false);
  assert.equal(isAllowedByARule({ id: "USLACKBOT", is_bot: true }, "UBOT"), false);
});

test("extractDuckChatApiResponse handles success and failure envelopes", () => {
  assert.equal(
    extractDuckChatApiResponse({ success: true, data: { response: "안녕하세요!" } }),
    "안녕하세요!"
  );
  assert.throws(
    () =>
      extractDuckChatApiResponse({
        success: false,
        error: { code: "VALIDATION_ERROR", message: "bad input" },
      }),
    /VALIDATION_ERROR: bad input/
  );
});

test("extractDuckChatCliResponse parses JSON response and falls back to plain text", () => {
  assert.equal(
    extractDuckChatCliResponse(JSON.stringify({ response: "CLI 답변" })),
    "CLI 답변"
  );
  assert.equal(extractDuckChatCliResponse("plain answer"), "plain answer");
  assert.throws(
    () => extractDuckChatCliResponse(JSON.stringify({ error: "terms not accepted" })),
    /terms not accepted/
  );
});

test("buildDuckChatPrompt injects context and respects maxLength", () => {
  const prompt = buildDuckChatPrompt({
    channelId: "C123",
    threadTs: "100.1",
    currentTs: "100.2",
    currentSender: "silent",
    currentText: "<@U_DUCK> 요약해줘",
    channelMessages: [{ ts: "99.1", user: "U_MUSE", text: "a".repeat(200) }],
    threadMessages: [{ ts: "100.1", user: "U_HERMES", text: "기존 스레드 메시지" }],
    resolveName: (id) => ({ U_DUCK: "DuckChat", U_MUSE: "Muse_Bot", U_HERMES: "Hermes" }[id] || id),
    maxLength: 300,
  });
  assert.ok(prompt.length <= 300);
  assert.match(prompt, /@DuckChat 요약해줘/);
});

test("splitSlackMessage splits long messages cleanly", () => {
  const long = "a".repeat(4000) + "\n" + "b".repeat(100);
  const chunks = splitSlackMessage(long, 3900);
  assert.equal(chunks.length, 2);
  assert.ok(chunks[0].length <= 3900);
});
