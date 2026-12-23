import test from "node:test";
import assert from "node:assert/strict";
import {
  parseDotEnv,
  isAllowedByARule,
  resolveAllowedUsersConfig,
  shouldHandleSlackEvent,
  extractRunResultText,
  buildClinePrompt,
  splitSlackMessage,
  truncatePromptForArg,
} from "./bridge.mjs";

test("parseDotEnv parses quoted and unquoted keys", () => {
  const env = parseDotEnv(`
# comment
CLINE_SLACK_BOT_TOKEN="xoxb-123"
export CLINE_SLACK_APP_TOKEN='xapp-456'
PLAIN=hello
`);
  assert.equal(env.CLINE_SLACK_BOT_TOKEN, "xoxb-123");
  assert.equal(env.CLINE_SLACK_APP_TOKEN, "xapp-456");
  assert.equal(env.PLAIN, "hello");
});

test("shouldHandleSlackEvent enforces mention-only in channels and allows DM", () => {
  const selfUser = "U0CV8ESS6RE";
  const selfBot = "B0CV8ESS6DN";

  assert.equal(
    shouldHandleSlackEvent(
      { type: "message", channel: "C1", ts: "1.1", user: "U1", text: "hello" },
      selfUser,
      selfBot
    ),
    false
  );
  assert.equal(
    shouldHandleSlackEvent(
      {
        type: "message",
        channel: "C1",
        ts: "1.2",
        user: "U1",
        thread_ts: "1.0",
        text: "unmentioned thread reply",
      },
      selfUser,
      selfBot
    ),
    false
  );
  assert.equal(
    shouldHandleSlackEvent(
      {
        type: "app_mention",
        channel: "C1",
        ts: "1.3",
        user: "U1",
        text: "<@U0CV8ESS6RE> hi",
      },
      selfUser,
      selfBot
    ),
    true
  );
  assert.equal(
    shouldHandleSlackEvent(
      {
        type: "message",
        channel: "D1",
        channel_type: "im",
        ts: "1.4",
        user: "U1",
        text: "dm hi",
      },
      selfUser,
      selfBot
    ),
    true
  );
  assert.equal(
    shouldHandleSlackEvent(
      {
        type: "app_mention",
        channel: "C1",
        ts: "1.5",
        user: selfUser,
        text: "<@U0CV8ESS6RE> loop",
      },
      selfUser,
      selfBot
    ),
    false
  );
});

test("extractRunResultText prefers run_result over agent_event done", () => {
  const ndjson = [
    JSON.stringify({ type: "agent_event", event: { type: "content_update", text: "working..." } }),
    JSON.stringify({ type: "agent_event", event: { type: "done", text: "fallback done" } }),
    JSON.stringify({ type: "run_result", finishReason: "completed", text: "final answer" }),
  ].join("\n");
  assert.equal(extractRunResultText(ndjson), "final answer");
});

test("buildClinePrompt injects channel and thread context", () => {
  const prompt = buildClinePrompt({
    channelId: "C0CU80HNZC5",
    threadTs: "100.1",
    currentTs: "100.2",
    currentSender: "silent",
    currentText: "<@U0CV8ESS6RE> summarize",
    channelMessages: [{ ts: "99.1", user: "U0CV81XE0GY", text: "Final decision: GitHub + Slack" }],
    threadMessages: [{ ts: "100.1", user: "U0CUCHYN3SA", text: "Gateway online" }],
    resolveName: (id) => ({ U0CV81XE0GY: "Muse_Bot", U0CUCHYN3SA: "Hermes", U0CV8ESS6RE: "Cline_Bot" }[id] || id),
  });
  assert.match(prompt, /Recent Channel Messages/);
  assert.match(prompt, /Muse_Bot: Final decision: GitHub \+ Slack/);
  assert.match(prompt, /Current Thread Messages/);
  assert.match(prompt, /Hermes: Gateway online/);
  assert.match(prompt, /@Cline_Bot summarize/);
});

test("splitSlackMessage splits long messages cleanly", () => {
  const long = "a".repeat(4000) + "\n" + "b".repeat(100);
  const chunks = splitSlackMessage(long, 3900);
  assert.equal(chunks.length, 2);
  assert.ok(chunks[0].length <= 3900);
});

test("isAllowedByARule admits bots and owners/admins only", () => {
  assert.equal(isAllowedByARule({ id: "U1", is_owner: true }, "UBOT"), true);
  assert.equal(isAllowedByARule({ id: "U2", is_admin: true }, "UBOT"), true);
  assert.equal(isAllowedByARule({ id: "U3", is_bot: true }, "UBOT"), true);
  assert.equal(isAllowedByARule({ id: "U4", is_bot: false }, "UBOT"), false);
  assert.equal(isAllowedByARule({ id: "UBOT", is_bot: true }, "UBOT"), false);
  assert.equal(isAllowedByARule({ id: "USLACKBOT", is_bot: true }, "UBOT"), false);
  assert.equal(isAllowedByARule({ id: "U5", is_owner: true, deleted: true }, "UBOT"), false);
});

test("resolveAllowedUsersConfig reads AGENT_SLACK_ALLOWED_CHANNEL and override", () => {
  const cfg = resolveAllowedUsersConfig({
    env: {},
    fileEnv: {
      AGENT_SLACK_ALLOWED_CHANNEL: "auto",
      CLINE_SLACK_ALLOWED_USERS: "U1, U2",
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

test("shouldHandleSlackEvent filters by allowedUsers when provided", () => {
  const allowed = new Set(["U_OWNER"]);
  assert.equal(
    shouldHandleSlackEvent(
      { type: "app_mention", channel: "C1", ts: "1.6", user: "U_GUEST", text: "<@U0CV8ESS6RE> hi" },
      "U0CV8ESS6RE",
      "B0CV8ESS6DN",
      allowed
    ),
    false
  );
  assert.equal(
    shouldHandleSlackEvent(
      { type: "app_mention", channel: "C1", ts: "1.7", user: "U_OWNER", text: "<@U0CV8ESS6RE> hi" },
      "U0CV8ESS6RE",
      "B0CV8ESS6DN",
      allowed
    ),
    true
  );
});

test("truncatePromptForArg keeps short prompts and trims middle of long ones", () => {
  assert.equal(truncatePromptForArg("hello"), "hello");
  const long = "H".repeat(5000) + "M".repeat(30000) + "CURRENT_REQUEST";
  const trimmed = truncatePromptForArg(long, 24000);
  assert.ok(trimmed.length <= 24000);
  assert.ok(trimmed.startsWith("H".repeat(4000)));
  assert.ok(trimmed.endsWith("CURRENT_REQUEST"));
  assert.match(trimmed, /older Slack context omitted/);
});

test("truncatePromptForArg accounts for quote escaping in length", () => {
  const quoted = '"'.repeat(30000) + "CURRENT_REQUEST";
  const trimmed = truncatePromptForArg(quoted, 24000);
  const escapedLen = trimmed.length + (trimmed.match(/["\\]/g) || []).length;
  assert.ok(escapedLen <= 24000);
  assert.ok(trimmed.endsWith("CURRENT_REQUEST"));
});
