import test from "node:test";
import assert from "node:assert/strict";
import {
  parseDotEnv,
  resolveAllowedUsersConfig,
  resolveRelayProfileConfig,
  resolveRelayProfilesConfig,
  isBroadcastAnnouncement,
  shouldHandleSlackEvent,
  parseRelayCommand,
  buildRelayMessages,
  replaceMentions,
  splitSlackMessage,
  classifyRelayError,
  formatRelayErrorReply,
  sanitizeDebugText,
  buildApprovalBlocks,
  parseApprovalAction,
  SlackRelayBridge,
} from "./bridge.mjs";

test("parseDotEnv parses values and strips quotes", () => {
  const parsed = parseDotEnv(`RELAY_DEFAULT_MODEL="devin"\n# skip\nexport OPEN_AGENT_RELAY_URL='http://127.0.0.1:8787'`);
  assert.equal(parsed.RELAY_DEFAULT_MODEL, "devin");
  assert.equal(parsed.OPEN_AGENT_RELAY_URL, "http://127.0.0.1:8787");
});

test("SlackRelayBridge default relayUrl uses the agent-bridge port 14674", () => {
  const bridge = new SlackRelayBridge({ botToken: "xoxb-test", appToken: "xapp-test" });
  assert.equal(bridge.relayUrl, "http://127.0.0.1:14674");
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

test("resolveRelayProfilesConfig supports multi-bot mode in one process", () => {
  const env = {
    RELAY_SLACK_BOT_TOKEN: "xoxb-r",
    RELAY_SLACK_APP_TOKEN: "xapp-r",
    CLINE_SLACK_BOT_TOKEN: "xoxb-c",
    CLINE_SLACK_APP_TOKEN: "xapp-c",
    RELAY_DEFAULT_MODEL: "junie",
    RELAY_PREFIX_MODEL: "true",
  };
  const profiles = resolveRelayProfilesConfig({ env, fileEnv: {}, argv: ["--profiles", "relay,cline"] });
  assert.equal(profiles.length, 2);
  assert.equal(profiles[0].name, "relay");
  assert.equal(profiles[0].botToken, "xoxb-r");
  assert.equal(profiles[0].defaultModel, "junie");
  assert.equal(profiles[0].prefixModel, true);
  assert.equal(profiles[1].name, "cline");
  assert.equal(profiles[1].botToken, "xoxb-c");
  // 공통 RELAY_* 값이 전용 봇으로 새지 않는다.
  assert.equal(profiles[1].defaultModel, "cline");
  assert.equal(profiles[1].prefixModel, false);

  // 환경 변수로도 지정할 수 있고, 중복은 제거된다.
  const fromEnv = resolveRelayProfilesConfig({
    env: { ...env, RELAY_PROFILES: "cline, cline" },
    fileEnv: {},
    argv: [],
  });
  assert.equal(fromEnv.length, 1);
  assert.equal(fromEnv[0].name, "cline");

  // 프로필별 기본 모델 설정값이 우선한다.
  const custom = resolveRelayProfilesConfig({
    env: { ...env, CLINE_DEFAULT_MODEL: "kilo" },
    fileEnv: {},
    argv: ["--profiles=cline"],
  });
  assert.equal(custom[0].defaultModel, "kilo");

  // 지정이 없으면 기존 단일 봇 동작 그대로다.
  const single = resolveRelayProfilesConfig({ env, fileEnv: {}, argv: [] });
  assert.equal(single.length, 1);
  assert.equal(single[0].tokenPrefix, "RELAY");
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
  assert.match(messages[0].content, /exact final reply text/);
  assert.match(messages[1].content, /Muse_Bot: 이전 글/);
  assert.match(messages[1].content, /요약해줘/);
});

test("splitSlackMessage splits cleanly under maxLen", () => {
  const chunks = splitSlackMessage("x\n".repeat(3000), 1000);
  assert.ok(chunks.length > 1);
  assert.ok(chunks.every((c) => c.length <= 1000));
});

test("formatRelayErrorReply includes debug info without secrets", () => {
  const err = new Error("fetch failed");
  err.cause = Object.assign(new Error("connect ECONNREFUSED 127.0.0.1:14674"), { code: "ECONNREFUSED" });
  err.attempts = 13;
  err.elapsedMs = 60123;
  const reply = formatRelayErrorReply({
    model: "cline",
    err,
    stage: "agent-bridge 호출 (최종 에이전트 전달)",
    relayUrl: "http://127.0.0.1:14674",
    apiPath: "POST /v1/chat/completions",
    now: new Date("2026-12-23T09:14:00Z"),
  });
  assert.match(reply, /\[cline\] 처리 중 오류: fetch failed/);
  assert.match(reply, /단계: agent-bridge 호출/);
  assert.match(reply, /대상: http:\/\/127\.0\.0\.1:14674 \(모델 cline\)/);
  assert.match(reply, /오류 종류: 연결 거부 \(ECONNREFUSED/);
  assert.match(reply, /재시도: 13회 시도 후 포기/);
  assert.match(reply, /소요: 60\.1초/);
  assert.match(reply, /시각: 2026-12-23 18:14:00 KST/);
});

test("classifyRelayError and sanitizeDebugText cover http, timeout, tokens", () => {
  const httpErr = new Error("agent-bridge HTTP 500: boom");
  httpErr.httpStatus = 500;
  assert.equal(classifyRelayError(httpErr), "HTTP 오류 (HTTP 500)");
  assert.match(classifyRelayError(Object.assign(new Error("x"), { name: "AbortError" })), /시간 초과/);
  assert.equal(sanitizeDebugText("Bearer abc.def-123 xoxb-111-222"), "Bearer *** ***");
});

test("buildApprovalBlocks has allow/deny buttons with approval id", () => {
  const blocks = buildApprovalBlocks({ id: "apr_1", tool: "edit", target: "AGENTS.md", summary: "s", expires_at: "t" });
  const actions = blocks[1].elements;
  assert.equal(actions[0].action_id, "relay_approval_allow");
  assert.equal(actions[0].value, "apr_1");
  assert.equal(actions[1].action_id, "relay_approval_deny");
});

test("parseApprovalAction maps block_actions and rejects others", () => {
  assert.deepEqual(
    parseApprovalAction({ type: "block_actions", actions: [{ action_id: "relay_approval_allow", value: "apr_1" }] }),
    { decision: "allow", approvalId: "apr_1" }
  );
  assert.equal(parseApprovalAction({ type: "view_submission", actions: [] }), null);
  assert.equal(parseApprovalAction(null), null);
});
