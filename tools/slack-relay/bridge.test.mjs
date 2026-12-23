import test from "node:test";
import assert from "node:assert/strict";
import {
  parseDotEnv,
  resolveAllowedUsersConfig,
  resolveRelayProfileConfig,
  isBroadcastAnnouncement,
  shouldHandleSlackEvent,
  parseRelayCommand,
  buildRelayMessages,
  replaceMentions,
  splitSlackMessage,
} from "./bridge.mjs";

test("parseDotEnv parses values and strips quotes", () => {
  const parsed = parseDotEnv(`RELAY_DEFAULT_MODEL="devin"\n# skip\nexport OPEN_AGENT_RELAY_URL='http://127.0.0.1:8787'`);
  assert.equal(parsed.RELAY_DEFAULT_MODEL, "devin");
  assert.equal(parsed.OPEN_AGENT_RELAY_URL, "http://127.0.0.1:8787");
});

test("resolveAllowedUsersConfig stays empty when unset (fail closed)", () => {
  const res = resolveAllowedUsersConfig({ env: {}, fileEnv: {} });
  assert.deepEqual(res.overrideUsers, []);
  assert.equal(res.channelSpec, "");
});

test("resolveRelayProfileConfig supports shared hub and dedicated bot profiles", () => {
  const hub = resolveRelayProfileConfig({
    env: { RELAY_SLACK_BOT_TOKEN: "xoxb-r", RELAY_SLACK_APP_TOKEN: "xapp-r" },
    fileEnv: {},
    argv: [],
  });
  assert.equal(hub.tokenPrefix, "RELAY");
  assert.equal(hub.isDedicated, false);
  assert.equal(hub.defaultModel, "");
  assert.equal(hub.prefixModel, true);

  const cline = resolveRelayProfileConfig({
    env: {},
    fileEnv: { CLINE_SLACK_BOT_TOKEN: "xoxb-c", CLINE_SLACK_APP_TOKEN: "xapp-c" },
    argv: ["--profile", "cline"],
  });
  assert.equal(cline.tokenPrefix, "CLINE");
  assert.equal(cline.isDedicated, true);
  assert.equal(cline.botToken, "xoxb-c");
  assert.equal(cline.defaultModel, "cline");
  assert.equal(cline.prefixModel, false);
});

test("isBroadcastAnnouncement matches [공지], <!channel>, <!here> from non-bot users only", () => {
  const allow = new Set(["U_OK"]);
  const notice = { type: "message", user: "U_OK", channel: "C1", ts: "2.0", text: "[공지] 조직개편 안내" };
  const channelPing = { type: "message", user: "U_OK", channel: "C1", ts: "2.1", text: "<!channel> 확인" };
  const botNotice = { type: "message", user: "U_OK", bot_id: "B1", channel: "C1", ts: "2.2", text: "[공지] 봇 메시지" };
  assert.equal(isBroadcastAnnouncement(notice, "USELF"), true);
  assert.equal(isBroadcastAnnouncement(channelPing, "USELF"), true);
  assert.equal(isBroadcastAnnouncement(botNotice, "USELF"), false);
  assert.equal(shouldHandleSlackEvent(notice, "USELF", "BSELF", allow), true);
});

test("parseRelayCommand supports /models, /help, /model prompt, and default fallback", () => {
  assert.deepEqual(parseRelayCommand("<@U1> /models", "U1", "devin"), {
    command: "models",
    model: "",
    text: "",
  });
  assert.deepEqual(parseRelayCommand("<@U1> /help", "U1", "devin"), {
    command: "help",
    model: "",
    text: "",
  });
  assert.deepEqual(parseRelayCommand("<@U1> /claude 이 코드 봐줘", "U1", "devin"), {
    command: "chat",
    model: "claude",
    text: "이 코드 봐줘",
  });
  assert.deepEqual(parseRelayCommand("<@U1> 기본 질문", "U1", "devin"), {
    command: "chat",
    model: "devin",
    text: "기본 질문",
  });
});

test("shouldHandleSlackEvent enforces mention, IM, self filter, and allowlist", () => {
  const allow = new Set(["U_OK"]);
  assert.equal(
    shouldHandleSlackEvent({ type: "app_mention", user: "U_OK", channel: "C1", ts: "1.0", text: "<@USELF> /devin hi" }, "USELF", "BSELF", allow),
    true
  );
  assert.equal(
    shouldHandleSlackEvent({ type: "message", user: "U_OK", channel: "C1", ts: "1.1", text: "plain" }, "USELF", "BSELF", allow),
    false
  );
  assert.equal(
    shouldHandleSlackEvent({ type: "message", channel_type: "im", user: "U_NO", channel: "D1", ts: "1.2", text: "hi" }, "USELF", "BSELF", allow),
    false
  );
});

test("replaceMentions handles underscore IDs", () => {
  assert.equal(replaceMentions("hi <@U01_XYZ>", (id) => `user_${id}`), "hi @user_U01_XYZ");
});

test("buildRelayMessages produces OpenAI system/user messages", () => {
  const messages = buildRelayMessages({
    targetModel: "devin",
    channelId: "C1",
    threadTs: "10.0",
    currentTs: "11.0",
    currentSender: "silent",
    currentText: "요약해줘",
    channelMessages: [{ ts: "9.0", user: "U1", text: "이전 글" }],
    threadMessages: [{ ts: "10.0", user: "U2", text: "스레드 시작" }],
    resolveName: (id) => ({ U1: "Muse_Bot", U2: "Pickle_Bot" }[id] || id),
  });
  assert.equal(messages.length, 2);
  assert.equal(messages[0].role, "system");
  assert.match(messages[0].content, /devin/);
  assert.match(messages[1].content, /Muse_Bot: 이전 글/);
  assert.match(messages[1].content, /요약해줘/);
});

test("splitSlackMessage splits cleanly under maxLen", () => {
  const chunks = splitSlackMessage("x\n".repeat(3000), 1000);
  assert.ok(chunks.length > 1);
  assert.ok(chunks.every((c) => c.length <= 1000));
});
