import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const DEFAULT_REPO_ROOT = path.resolve(__dirname, "..", "..", "..", "..");
process.on("unhandledRejection", (e) => { console.error("[fatal] unhandledRejection:", e); process.exit(1); });
process.on("uncaughtException", (e) => { console.error("[fatal] uncaughtException:", e); process.exit(1); });

export function parseDotEnv(content) {
  const result = {};
  for (const rawLine of String(content || "").split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const stripped = line.startsWith("export ") ? line.slice(7).trim() : line;
    const eq = stripped.indexOf("=");
    if (eq <= 0) continue;
    const key = stripped.slice(0, eq).trim();
    let val = stripped.slice(eq + 1).trim();
    if (
      (val.startsWith('"') && val.endsWith('"')) ||
      (val.startsWith("'") && val.endsWith("'"))
    ) {
      val = val.slice(1, -1);
    }
    result[key] = val;
  }
  return result;
}

export function isAllowedByARule(user, selfUserId) {
  if (!user || typeof user !== "object") return false;
  if (!user.id || user.deleted) return false;
  if (user.id === "USLACKBOT") return false;
  if (selfUserId && user.id === selfUserId) return false;
  return Boolean(user.is_bot || user.is_owner || user.is_admin);
}

export function resolveAllowedUsersConfig({
  env = process.env,
  fileEnv = {},
  tokenPrefix = "RELAY",
} = {}) {
  const key = `${tokenPrefix}_SLACK_ALLOWED_USERS`;
  const overrideRaw = String(
    env[key] ??
      fileEnv[key] ??
      env.RELAY_SLACK_ALLOWED_USERS ??
      fileEnv.RELAY_SLACK_ALLOWED_USERS ??
      ""
  ).trim();
  const overrideUsers = overrideRaw
    ? overrideRaw
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean)
    : [];
  const channelSpec = String(
    env.AGENT_SLACK_ALLOWED_CHANNEL ?? fileEnv.AGENT_SLACK_ALLOWED_CHANNEL ?? ""
  ).trim();
  return { overrideUsers, channelSpec };
}

/**
 * Resolves single-bot or multi-bot configuration from env/fileEnv/CLI args.
 * Examples:
 *   (no profile)            -> prefix=RELAY,  reads RELAY_SLACK_*_TOKEN,  prefixModel=true
 *   --profile cline         -> prefix=CLINE,  reads CLINE_SLACK_*_TOKEN,  defaultModel="cline", prefixModel=false
 *   RELAY_TOKEN_PREFIX=JUNIE -> prefix=JUNIE, reads JUNIE_SLACK_*_TOKEN,  defaultModel="junie", prefixModel=false
 */
export function resolveRelayProfileConfig({
  env = process.env,
  fileEnv = {},
  argv = process.argv.slice(2),
  profile: profileArg = "",
} = {}) {
  let profile = String(profileArg || "").trim();
  for (let i = 0; i < argv.length; i += 1) {
    const arg = String(argv[i] || "");
    if (arg === "--profile" && argv[i + 1]) {
      profile = String(argv[i + 1]).trim();
      i += 1;
    } else if (arg.startsWith("--profile=")) {
      profile = arg.slice("--profile=".length).trim();
    }
  }
  const rawPrefix =
    profile ||
    String(env.RELAY_TOKEN_PREFIX ?? fileEnv.RELAY_TOKEN_PREFIX ?? "RELAY").trim() ||
    "RELAY";
  const tokenPrefix = rawPrefix.toUpperCase().replace(/[^A-Z0-9_]/g, "_");
  const isDedicated = tokenPrefix !== "RELAY";

  const botToken =
    env[`${tokenPrefix}_SLACK_BOT_TOKEN`] ||
    fileEnv[`${tokenPrefix}_SLACK_BOT_TOKEN`] ||
    "";
  const appToken =
    env[`${tokenPrefix}_SLACK_APP_TOKEN`] ||
    fileEnv[`${tokenPrefix}_SLACK_APP_TOKEN`] ||
    "";

  // 프로필별 설정값이 공통 RELAY_* 값보다 우선한다.
  // 예: CLINE_DEFAULT_MODEL, CLINE_PREFIX_MODEL
  // 공통 RELAY_* 값은 기본 봇 전용이다. 다중 봇 모드에서 전용 봇으로 새지 않게 한다.
  const defaultModel = String(
    env[`${tokenPrefix}_DEFAULT_MODEL`] ??
      fileEnv[`${tokenPrefix}_DEFAULT_MODEL`] ??
      (isDedicated
        ? tokenPrefix.toLowerCase()
        : env.RELAY_DEFAULT_MODEL ?? fileEnv.RELAY_DEFAULT_MODEL ?? "")
  ).trim();

  const prefixEnv =
    env[`${tokenPrefix}_PREFIX_MODEL`] ??
    fileEnv[`${tokenPrefix}_PREFIX_MODEL`] ??
    (isDedicated ? undefined : env.RELAY_PREFIX_MODEL ?? fileEnv.RELAY_PREFIX_MODEL);
  const prefixModel =
    prefixEnv === undefined || String(prefixEnv).trim() === ""
      ? !isDedicated
      : String(prefixEnv).toLowerCase() !== "false" && String(prefixEnv) !== "0";

  return {
    name: tokenPrefix.toLowerCase(),
    tokenPrefix,
    isDedicated,
    botToken,
    appToken,
    defaultModel,
    prefixModel,
  };
}

/**
 * 다중 봇 모드 설정. 한 프로세스가 여러 봇 토큰을 받아 프로필별로 라우팅한다.
 * Examples:
 *   --profiles relay,cline   -> RELAY_SLACK_* + CLINE_SLACK_* 두 봇
 *   RELAY_PROFILES=relay,cline (환경 변수·.env)
 *   --profile cline          -> 단일 봇 (기존 동작)
 *   (없음)                   -> 기본 봇 1개 (기존 동작)
 */
export function resolveRelayProfilesConfig({
  env = process.env,
  fileEnv = {},
  argv = process.argv.slice(2),
} = {}) {
  let profilesRaw = "";
  for (let i = 0; i < argv.length; i += 1) {
    const arg = String(argv[i] || "");
    if (arg === "--profiles" && argv[i + 1]) {
      profilesRaw = String(argv[i + 1]).trim();
      i += 1;
    } else if (arg.startsWith("--profiles=")) {
      profilesRaw = arg.slice("--profiles=".length).trim();
    }
  }
  if (!profilesRaw) {
    profilesRaw = String(env.RELAY_PROFILES ?? fileEnv.RELAY_PROFILES ?? "").trim();
  }
  if (!profilesRaw) {
    return [resolveRelayProfileConfig({ env, fileEnv, argv })];
  }
  const names = [
    ...new Set(
      profilesRaw
        .split(",")
        .map((s) => s.trim().toLowerCase())
        .filter(Boolean)
    ),
  ];
  if (names.length === 0) {
    return [resolveRelayProfileConfig({ env, fileEnv, argv })];
  }
  return names.map((name) =>
    resolveRelayProfileConfig({ env, fileEnv, argv: [], profile: name })
  );
}

export function isBroadcastAnnouncement(event, selfUserId = "") {
  if (!event || typeof event !== "object") return false;
  if (event.type !== "message" || event.subtype) return false;
  if (event.bot_id) return false;
  if (selfUserId && event.user === selfUserId) return false;
  const text = String(event.text || "");
  return (
    text.includes("[공지]") ||
    text.includes("<!channel>") ||
    text.includes("<!here>")
  );
}

export function shouldHandleSlackEvent(event, selfUserId, selfBotId, allowedUsers = null) {
  if (!event || typeof event !== "object") return false;
  if (event.type !== "app_mention" && event.type !== "message") return false;
  if (event.subtype) return false;
  if (selfUserId && event.user === selfUserId) return false;
  if (selfBotId && event.bot_id === selfBotId) return false;
  if (!event.channel || !event.ts) return false;
  if (allowedUsers && allowedUsers.size > 0) {
    if (!event.user || !allowedUsers.has(event.user)) return false;
  }

  if (event.type === "app_mention") return true;
  if (event.channel_type === "im") return true;
  if (
    selfUserId &&
    typeof event.text === "string" &&
    event.text.includes(`<@${selfUserId}>`)
  ) {
    return true;
  }
  if (isBroadcastAnnouncement(event, selfUserId)) {
    return true;
  }
  return false;
}

export function replaceMentions(text, resolveName = (id) => id) {
  return String(text || "").replace(/<@([A-Z0-9_]+)>/g, (_, id) => `@${resolveName(id)}`);
}

/**
 * Parses leading slash command after stripping bot mention.
 * Examples:
 *   "<@U_RELAY> /models"        -> { command: "models", model: "", text: "" }
 *   "<@U_RELAY> /devin 요약해줘" -> { command: "chat", model: "devin", text: "요약해줘" }
 *   "<@U_RELAY> 그냥 질문"       -> { command: "chat", model: defaultModel, text: "그냥 질문" }
 */
export function parseRelayCommand(rawText, selfUserId = "", defaultModel = "") {
  let text = String(rawText || "").trim();
  if (selfUserId) {
    text = text.replace(new RegExp(`<@${selfUserId}>`, "g"), "").trim();
  } else {
    text = text.replace(/^<@[A-Z0-9_]+>\s*/, "").trim();
  }

  if (/^\/(models|list)\b/i.test(text)) {
    return { command: "models", model: "", text: "" };
  }
  if (/^\/(help)\b/i.test(text)) {
    return { command: "help", model: "", text: "" };
  }
  const match = text.match(/^\/([A-Za-z0-9._-]{1,64})(?:\s+([\s\S]*))?$/);
  if (match) {
    return {
      command: "chat",
      model: match[1],
      text: (match[2] || "").trim(),
    };
  }
  return {
    command: "chat",
    model: defaultModel,
    text,
  };
}

export function buildRelayMessages({
  targetModel,
  channelId,
  threadTs,
  currentTs,
  currentSender,
  currentText,
  channelMessages = [],
  threadMessages = [],
  resolveName = (id) => id,
}) {
  const system = [
    `You are '${targetModel}' replying inside a Slack workspace via OpenAgentRelay.`,
    "Respond concisely in Korean unless the user asks for another language.",
    "Output only your final Slack reply, without intermediate narration or a description of what you did.",
    "If your tool requires a completion or submission summary, put the exact final reply text in it, not a summary of the work.",
    `Channel: ${channelId}${threadTs ? ` (thread ${threadTs})` : ""}`,
  ].join("\n");

  const formatMsgs = (msgs) =>
    msgs
      .slice()
      .sort((a, b) => Number(a.ts || 0) - Number(b.ts || 0))
      .map((m) => {
        const sender = m.user ? resolveName(m.user) : m.username || m.bot_id || "unknown";
        return `${sender}: ${replaceMentions(m.text || "", resolveName)}`;
      });

  const cLines = formatMsgs(channelMessages.filter((m) => m.ts !== currentTs));
  const tLines = formatMsgs(threadMessages.filter((m) => m.ts !== currentTs));

  const parts = [];
  if (cLines.length > 0) parts.push(`Recent Channel Messages:\n${cLines.join("\n")}`);
  if (tLines.length > 0) parts.push(`Current Thread Messages:\n${tLines.join("\n")}`);
  parts.push(`Current Message (${currentSender}, ts=${currentTs}):\n${replaceMentions(currentText, resolveName)}`);

  return [
    { role: "system", content: system },
    { role: "user", content: parts.join("\n\n") },
  ];
}

export function splitSlackMessage(text, maxLen = 3900) {
  const input = String(text || "").trim();
  if (!input) return [];
  if (input.length <= maxLen) return [input];
  const chunks = [];
  let remaining = input;
  while (remaining.length > maxLen) {
    let idx = remaining.lastIndexOf("\n", maxLen);
    if (idx < Math.floor(maxLen * 0.5)) {
      idx = maxLen;
    }
    chunks.push(remaining.slice(0, idx).trimEnd());
    remaining = remaining.slice(idx).trimStart();
  }
  if (remaining) chunks.push(remaining);
  return chunks;
}

// 오류 답글에 붙일 디버깅 정보. 비밀값(토큰 등)은 넣지 않고 가린다.
export function sanitizeDebugText(text, maxLen = 300) {
  return String(text || "")
    .replace(/Bearer\s+[A-Za-z0-9._~+/=-]+/gi, "Bearer ***")
    .replace(/\b(xox[baprs]-[A-Za-z0-9-]+|xapp-[A-Za-z0-9-]+)\b/g, "***")
    .slice(0, maxLen);
}

export function classifyRelayError(err) {
  const code = err?.cause?.code || err?.code || "";
  if (err?.name === "AbortError" || err?.name === "TimeoutError") {
    return "시간 초과 (응답 대기 한계 초과)";
  }
  if (code === "ECONNREFUSED") return "연결 거부 (ECONNREFUSED, 대상이 안 떠 있거나 재기동 중)";
  if (code === "ECONNRESET") return "연결 끊김 (ECONNRESET)";
  if (code === "ETIMEDOUT") return "연결 시간 초과 (ETIMEDOUT)";
  if (code === "ENOTFOUND" || code === "EAI_AGAIN") return `주소 해석 실패 (${code})`;
  if (err?.relayKind === "non-json") return `비JSON 응답 (HTTP ${err.httpStatus ?? "?"})`;
  if (err?.httpStatus) return `HTTP 오류 (HTTP ${err.httpStatus})`;
  if (code) return `네트워크 오류 (${code})`;
  return "기타 오류";
}

function formatKstTime(date) {
  const parts = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(date);
  return `${parts} KST`;
}

/**
 * 최종 에이전트에 닿지 못했을 때 Slack 답글에 붙이는 디버깅 정보.
 * 단계·대상·오류 종류·재시도·시각만 담고 비밀값은 담지 않는다.
 */
export function formatRelayErrorReply({
  model = "",
  err,
  stage = "OpenAgentRelay 호출",
  relayUrl = "",
  apiPath = "",
  now = new Date(),
} = {}) {
  const lines = [
    `[${model || "relay"}] 처리 중 오류: ${sanitizeDebugText(err?.message || err)}`,
    "디버깅 정보:",
    `- 단계: ${stage}${apiPath ? ` (${apiPath})` : ""}`,
  ];
  if (relayUrl) lines.push(`- 대상: ${relayUrl}${model ? ` (모델 ${model})` : ""}`);
  lines.push(`- 오류 종류: ${classifyRelayError(err)}`);
  const causeMsg = err?.cause?.message;
  if (causeMsg && causeMsg !== err?.message) {
    lines.push(`- 원인: ${sanitizeDebugText(causeMsg)}`);
  }
  if (Number.isFinite(err?.attempts) && err.attempts > 1) {
    lines.push(`- 재시도: ${err.attempts}회 시도 후 포기`);
  }
  if (Number.isFinite(err?.elapsedMs)) {
    lines.push(`- 소요: ${(err.elapsedMs / 1000).toFixed(1)}초`);
  }
  lines.push(`- 시각: ${formatKstTime(now)}`);
  return lines.join("\n");
}

export function shouldTriggerProactiveCandidate(
  event,
  {
    mode = "off",
    lastTriggeredAt = 0,
    nowMs = Date.now(),
    cooldownMs = 600_000,
    keywords = ["relay", "cline", "junie", "kilo", "freebuff", "m11", "ci", "vaaya", "setup", "docker"],
  } = {}
) {
  if (mode !== "shadow" && mode !== "on") return false;
  if (!event || event.bot_id || event.subtype === "bot_message") return false;
  const text = String(event.text || "").trim();
  if (!text || text.length < 4) return false;
  if (nowMs - lastTriggeredAt < cooldownMs) return false;
  if (/[?？]|(있을까|있니|어때|어떻게|뭐야|알려|추천|가능해|맞아|왜\s)/.test(text)) {
    return true;
  }
  const lower = text.toLowerCase();
  return keywords.some((kw) => kw && lower.includes(kw));
}


export function buildApprovalBlocks(approval) {
  return [
    {
      type: "section",
      text: {
        type: "mrkdwn",
        text: `*승인 요청*\n도구: \`${approval.tool}\`\n대상: ${approval.target || "-"}\n${approval.summary || ""}\n만료: ${approval.expires_at || "-"}`,
      },
    },
    {
      type: "actions",
      elements: [
        { type: "button", text: { type: "plain_text", text: "허용" }, style: "primary", action_id: "relay_approval_allow", value: approval.id },
        { type: "button", text: { type: "plain_text", text: "거절" }, style: "danger", action_id: "relay_approval_deny", value: approval.id },
      ],
    },
  ];
}

export function parseApprovalAction(payload) {
  if (!payload || payload.type !== "block_actions") return null;
  const action = (payload.actions || [])[0];
  if (!action) return null;
  if (action.action_id === "relay_approval_allow") return { decision: "allow", approvalId: action.value };
  if (action.action_id === "relay_approval_deny") return { decision: "deny", approvalId: action.value };
  return null;
}

class SlackRelayBridge {
  constructor({
    profileName = "relay",
    botToken,
    appToken,
    relayUrl = "http://127.0.0.1:8787",
    relayToken = "",
    defaultModel = "",
    prefixModel = true,
    channelLimit = 12,
    threadLimit = 20,
    timeoutSec = 300,
    allowedUsersOverride = [],
    allowedChannelSpec = "",
    proactiveMode = (process.env.RELAY_PROACTIVE_MODE || "off").toLowerCase(),
    proactiveModel = (process.env.RELAY_PROACTIVE_MODEL || "junie").trim(),
    proactiveCooldownMs = Number(process.env.RELAY_PROACTIVE_COOLDOWN_MS || 600_000),
  }) {
    this.profileName = profileName;
    this.botToken = botToken;
    this.appToken = appToken;
    this.relayUrl = relayUrl.replace(/\/+$/, "");
    this.relayToken = relayToken;
    this.defaultModel = defaultModel;
    this.prefixModel = prefixModel;
    this.channelLimit = channelLimit;
    this.threadLimit = threadLimit;
    this.timeoutSec = timeoutSec;
    this.allowedUsersOverride = allowedUsersOverride;
    this.allowedChannelSpec = allowedChannelSpec;
    this.proactiveMode = ["shadow", "on"].includes(proactiveMode) ? proactiveMode : "off";
    this.proactiveModel = proactiveModel || defaultModel || "junie";
    this.proactiveCooldownMs = Number.isFinite(proactiveCooldownMs) && proactiveCooldownMs >= 0 ? proactiveCooldownMs : 600_000;

    this.selfUserId = "";
    this.selfBotId = "";
    this.allowedUsers = new Set();
    this.userCache = new Map();
    this.seenEvents = new Set();
    this.threadQueues = new Map();
    this.approvalCards = new Map();
    this.proactiveLastAt = new Map();
    this.ws = null;
    this.stopping = false;
  }

  log(msg) {
    console.log(`[slack-relay:${this.profileName} ${new Date().toISOString()}] ${msg}`);
  }

  async slackApi(method, { params = null, body = null, token = this.botToken } = {}) {
    const url = new URL(`https://slack.com/api/${method}`);
    if (params) {
      for (const [k, v] of Object.entries(params)) {
        if (v !== undefined && v !== null && v !== "") {
          url.searchParams.set(k, String(v));
        }
      }
    }
    const headers = { Authorization: `Bearer ${token}` };
    let reqBody;
    if (body !== null) {
      headers["Content-Type"] = "application/json; charset=utf-8";
      reqBody = JSON.stringify(body);
    }
    const res = await fetch(url, {
      method: body !== null ? "POST" : "GET",
      headers,
      body: reqBody,
    });
    const data = await res.json();
    if (!data.ok) {
      throw new Error(`Slack API ${method} failed: ${data.error || res.status}`);
    }
    return data;
  }

  async relayFetch(apiPath, { method = "GET", body = null } = {}) {
    const headers = {};
    if (this.relayToken) {
      headers.Authorization = `Bearer ${this.relayToken}`;
    }
    let reqBody;
    if (body !== null) {
      headers["Content-Type"] = "application/json; charset=utf-8";
      reqBody = JSON.stringify(body);
    }
    // Relay 동시 실행 상한(max_concurrent)에 걸린 429는 요청이 처리되지 않은
    // 상태라 재시도해도 중복 실행이 없다. Relay 재기동 중 연결 거부도 같다.
    const maxAttempts = 13;
    const startedAt = Date.now();
    for (let attempt = 1; ; attempt += 1) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), Math.max(10, this.timeoutSec) * 1000);
      try {
        const res = await fetch(`${this.relayUrl}${apiPath}`, {
          method,
          headers,
          body: reqBody,
          signal: controller.signal,
        });
        const text = await res.text();
        let data = {};
        try {
          data = JSON.parse(text);
        } catch {
          const nonJson = new Error(
            `OpenAgentRelay returned non-JSON (HTTP ${res.status}): ${text.slice(0, 200)}`
          );
          nonJson.relayKind = "non-json";
          nonJson.httpStatus = res.status;
          throw nonJson;
        }
        if (res.status === 429 && attempt < maxAttempts) {
          this.log(`Relay busy (429), retry ${attempt}/${maxAttempts - 1} in 5s`);
          await new Promise((resolve) => setTimeout(resolve, 5000));
          continue;
        }
        if (!res.ok) {
          const msg = data.error?.message || text.slice(0, 200);
          const httpErr = new Error(`OpenAgentRelay HTTP ${res.status}: ${msg}`);
          httpErr.httpStatus = res.status;
          throw httpErr;
        }
        return data;
      } catch (err) {
        if (err?.cause?.code === "ECONNREFUSED" && attempt < maxAttempts) {
          this.log(`Relay connection refused, retry ${attempt}/${maxAttempts - 1} in 5s`);
          await new Promise((resolve) => setTimeout(resolve, 5000));
          continue;
        }
        // Slack 오류 답글의 디버깅 정보용으로 시도 횟수와 소요 시간을 붙인다.
        if (err && typeof err === "object") {
          err.attempts = attempt;
          err.elapsedMs = Date.now() - startedAt;
        }
        throw err;
      } finally {
        clearTimeout(timer);
      }
    }
  }

  async resolveUserName(userId) {
    if (!userId) return "unknown";
    if (this.userCache.has(userId)) return this.userCache.get(userId);
    try {
      const data = await this.slackApi("users.info", { params: { user: userId } });
      const u = data.user || {};
      const name = u.profile?.display_name || u.profile?.real_name || u.name || userId;
      this.userCache.set(userId, name);
      return name;
    } catch {
      this.userCache.set(userId, userId);
      return userId;
    }
  }

  async resolveAllowedUsers() {
    if (this.allowedUsersOverride.length > 0) {
      this.allowedUsers = new Set(this.allowedUsersOverride);
      this.log(`Allowed users (source=override): ${[...this.allowedUsers].join(",")}`);
      return;
    }
    if (!this.allowedChannelSpec) {
      throw new Error(
        "AGENT_SLACK_ALLOWED_CHANNEL is not set (fail closed). Set AGENT_SLACK_ALLOWED_CHANNEL=auto or channel IDs, or RELAY_SLACK_ALLOWED_USERS."
      );
    }
    let channelIds = [];
    let source = "explicit";
    if (this.allowedChannelSpec.toLowerCase() === "auto") {
      source = "auto";
      const list = await this.slackApi("users.conversations", {
        params: { types: "public_channel,private_channel", limit: "200" },
      });
      channelIds = (list.channels || []).map((c) => c.id).filter(Boolean);
    } else {
      channelIds = this.allowedChannelSpec
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
    }
    if (channelIds.length === 0) {
      throw new Error(
        `AGENT_SLACK_ALLOWED_CHANNEL='${this.allowedChannelSpec}' resolved to zero channels (fail closed).`
      );
    }
    const memberIds = new Set();
    for (const ch of channelIds) {
      let cursor = "";
      do {
        const res = await this.slackApi("conversations.members", {
          params: { channel: ch, limit: "200", cursor },
        });
        for (const uid of res.members || []) memberIds.add(uid);
        cursor = res.response_metadata?.next_cursor || "";
      } while (cursor);
    }
    const allowed = new Set();
    for (const uid of memberIds) {
      try {
        const info = await this.slackApi("users.info", { params: { user: uid } });
        if (isAllowedByARule(info.user, this.selfUserId)) {
          allowed.add(uid);
        }
      } catch (err) {
        this.log(`users.info warning for ${uid}: ${err.message}`);
      }
    }
    if (allowed.size === 0) {
      throw new Error(
        `Allowed user resolution from AGENT_SLACK_ALLOWED_CHANNEL='${this.allowedChannelSpec}' yielded zero users (fail closed).`
      );
    }
    this.allowedUsers = allowed;
    this.log(
      `Allowed users (source=${source}, channels=${channelIds.length}): ${[...allowed].join(",")}`
    );
  }

  enqueueThread(threadKey, fn) {
    const prev = this.threadQueues.get(threadKey) || Promise.resolve();
    const next = prev
      .catch(() => {})
      .then(fn)
      .finally(() => {
        if (this.threadQueues.get(threadKey) === next) {
          this.threadQueues.delete(threadKey);
        }
      });
    this.threadQueues.set(threadKey, next);
    return next;
  }

  async handleEvent(event) {
    if (!shouldHandleSlackEvent(event, this.selfUserId, this.selfBotId, this.allowedUsers)) {
      return;
    }
    const dedupeKey = `${event.channel}:${event.ts}`;
    if (this.seenEvents.has(dedupeKey)) return;
    this.seenEvents.add(dedupeKey);
    if (this.seenEvents.size > 500) {
      const oldest = this.seenEvents.values().next().value;
      this.seenEvents.delete(oldest);
    }

    const threadTs = event.thread_ts || event.ts;
    const threadKey = `${event.channel}:${threadTs}`;

    const isDirectMention =
      event.type === "app_mention" ||
      event.channel_type === "im" ||
      Boolean(this.selfUserId && String(event.text || "").includes(`<@${this.selfUserId}>`));

    if (!isDirectMention && isBroadcastAnnouncement(event, this.selfUserId)) {
      try {
        await this.slackApi("reactions.add", {
          body: {
            channel: event.channel,
            timestamp: event.ts,
            name: "white_check_mark",
          },
        });
      } catch (err) {
        this.log(`reactions.add skipped: ${err.message}`);
      }
      return;
    }

    if (!isDirectMention) {
      const nowMs = Date.now();
      const lastAt = this.proactiveLastAt.get(event.channel) || 0;
      const shouldCheck = shouldTriggerProactiveCandidate(event, {
        mode: this.proactiveMode,
        lastTriggeredAt: lastAt,
        nowMs,
        cooldownMs: this.proactiveCooldownMs,
      });
      if (!shouldCheck) return;
      this.proactiveLastAt.set(event.channel, nowMs);
      return this.enqueueThread(threadKey, async () => {
        try {
          const data = await this.relayFetch("/v1/chat/completions", {
            method: "POST",
            body: {
              model: this.proactiveModel,
              messages: [
                {
                  role: "system",
                  content:
                    "You are an assistant quietly observing a Slack channel. Reply with a single short helpful Korean sentence ONLY if jumping in is genuinely useful right now. Otherwise reply with exactly: PASS",
                },
                { role: "user", content: String(event.text || "") },
              ],
            },
          });
          const answer = String(data?.choices?.[0]?.message?.content || "").trim();
          if (!answer || answer.toUpperCase() === "PASS") {
            this.log(`Proactive(${this.proactiveMode}) PASS ${event.channel}:${event.ts}`);
            return;
          }
          if (this.proactiveMode === "shadow") {
            await this.slackApi("reactions.add", {
              body: { channel: event.channel, timestamp: event.ts, name: "eyes" },
            });
            this.log(`Proactive(shadow) EYES ${event.channel}:${event.ts} candidate="${answer.slice(0, 120)}"`);
          } else {
            await this.slackApi("chat.postMessage", {
              body: { channel: event.channel, thread_ts: threadTs, text: answer },
            });
            this.log(`Proactive(on) REPLIED ${event.channel}:${event.ts}`);
          }
        } catch (err) {
          this.log(
            `Proactive(${this.proactiveMode}) error: ${classifyRelayError(err)}: ${err.message}` +
              ` (attempts=${err.attempts ?? 1}, elapsedMs=${err.elapsedMs ?? "?"})`
          );
        }
      });
    }

    return this.enqueueThread(threadKey, async () => {
      const parsed = parseRelayCommand(event.text || "", this.selfUserId, this.defaultModel);

      if (parsed.command === "help") {
        await this.slackApi("chat.postMessage", {
          body: {
            channel: event.channel,
            thread_ts: threadTs,
            text: "사용법: `/models` (활성 모델 목록) · `/<모델명> <질문>` (특정 에이전트 호출) · 일반 멘션은 기본 모델로 전달됩니다.",
          },
        });
        return;
      }

      if (parsed.command === "models") {
        let reply;
        try {
          const data = await this.relayFetch("/v1/models");
          const ids = (data.data || []).map((m) => `\`${m.id}\``);
          reply = ids.length > 0 ? `활성 에이전트: ${ids.join(", ")}` : "활성 에이전트가 없습니다.";
        } catch (err) {
          reply = formatRelayErrorReply({
            model: "relay",
            err,
            stage: "모델 목록 조회",
            relayUrl: this.relayUrl,
            apiPath: "GET /v1/models",
          });
        }
        await this.slackApi("chat.postMessage", {
          body: { channel: event.channel, thread_ts: threadTs, text: reply },
        });
        return;
      }

      if (!parsed.model) {
        let hint = "예: `/<모델명> 안녕` 또는 `/models`";
        try {
          const data = await this.relayFetch("/v1/models");
          const ids = (data.data || []).map((m) => m.id).filter(Boolean);
          if (ids.length > 0) {
            hint = `활성: ${ids.map((id) => `\`${id}\``).join(", ")} · 예: \`/${ids[0]} 안녕\``;
          }
        } catch {
          // keep generic hint if /v1/models is unavailable
        }
        await this.slackApi("chat.postMessage", {
          body: {
            channel: event.channel,
            thread_ts: threadTs,
            text: `호출할 모델명을 지정해 주세요. ${hint}`,
          },
        });
        return;
      }

      if (!parsed.text) {
        await this.slackApi("chat.postMessage", {
          body: {
            channel: event.channel,
            thread_ts: threadTs,
            text: `\`${parsed.model}\`에게 전달할 내용을 함께 입력해 주세요.`,
          },
        });
        return;
      }

      this.log(`Routing ${event.channel}:${event.ts} -> model=${parsed.model}`);

      let channelMessages = [];
      let threadMessages = [];
      try {
        const hist = await this.slackApi("conversations.history", {
          params: { channel: event.channel, limit: String(this.channelLimit) },
        });
        channelMessages = hist.messages || [];
      } catch (err) {
        this.log(`history fetch warning: ${err.message}`);
      }
      if (event.thread_ts) {
        try {
          const rep = await this.slackApi("conversations.replies", {
            params: { channel: event.channel, ts: event.thread_ts, limit: String(this.threadLimit) },
          });
          threadMessages = rep.messages || [];
        } catch (err) {
          this.log(`replies fetch warning: ${err.message}`);
        }
      }

      const userIds = new Set([event.user]);
      for (const m of [...channelMessages, ...threadMessages]) {
        if (m.user) userIds.add(m.user);
        for (const match of String(m.text || "").matchAll(/<@([A-Z0-9_]+)>/g)) {
          userIds.add(match[1]);
        }
      }
      for (const uid of userIds) {
        if (uid) await this.resolveUserName(uid);
      }
      const resolveName = (id) => this.userCache.get(id) || id;

      const messages = buildRelayMessages({
        targetModel: parsed.model,
        channelId: event.channel,
        threadTs: event.thread_ts || "",
        currentTs: event.ts,
        currentSender: resolveName(event.user),
        currentText: parsed.text,
        channelMessages,
        threadMessages,
        resolveName,
      });

      const useRuns =
        (this.profileName === "hermes" && parsed.model === "hermes") ||
        parsed.model === "cline";
      const apiPath = useRuns ? "POST /v1/runs" : "POST /v1/chat/completions";
      let answer;
      try {
        const prompt = messages.map((m) => m.content).join("\n\n");
        let content;
        if (useRuns) {
          content = await this.runViaRuns(parsed.model, event.channel, threadTs, prompt);
        } else {
          const res = await this.relayFetch("/v1/chat/completions", {
            method: "POST",
            body: { model: parsed.model, messages, stream: false },
          });
          content = res.choices?.[0]?.message?.content || "";
        }
        answer = content ? (this.prefixModel ? `[${parsed.model}] ${content}` : content) : `(빈 응답)`;
      } catch (err) {
        this.log(`Relay error (model=${parsed.model}): ${err.message}`);
        answer = formatRelayErrorReply({
          model: parsed.model,
          err,
          stage: "OpenAgentRelay 호출 (최종 에이전트 전달)",
          relayUrl: this.relayUrl,
          apiPath,
        });
      }

      for (const chunk of splitSlackMessage(answer)) {
        await this.slackApi("chat.postMessage", {
          body: { channel: event.channel, thread_ts: threadTs, text: chunk },
        });
      }
    });
  }


  async postApprovalCard(channel, threadTs, approval) {
    if (this.approvalCards.has(approval.id)) return;
    const blocks = buildApprovalBlocks(approval);
    const res = await this.slackApi("chat.postMessage", {
      body: { channel, thread_ts: threadTs, text: `승인 요청: ${approval.tool} ${approval.target || ""}`, blocks },
    });
    this.approvalCards.set(approval.id, { channel, ts: res.ts });
  }

  async handleInteractive(payload) {
    const action = parseApprovalAction(payload);
    if (!action) return;
    const userId = payload.user?.id || "";
    if (this.allowedUsers.size > 0 && !this.allowedUsers.has(userId)) {
      this.log(`Approval click ignored (user not allowed): ${userId}`);
      return;
    }
    let record;
    try {
      record = await this.relayFetch(`/v1/approvals/${action.approvalId}`, {
        method: "POST",
        body: { decision: action.decision, scope: "once", actor: userId },
      });
    } catch (err) {
      this.log(`Approval decide failed: ${err.message}`);
      return;
    }
    const card = this.approvalCards.get(action.approvalId);
    const channel = card?.channel || payload.channel?.id;
    const ts = card?.ts || payload.message?.ts;
    if (channel && ts) {
      const label = record.status === "allowed" ? "허용됨" : record.status === "denied" ? "거절됨" : record.status;
      await this.slackApi("chat.update", {
        body: { channel, ts, text: `승인 ${label}: ${record.tool} ${record.target || ""} (결정: <@${userId}>)`, blocks: [] },
      }).catch((err) => this.log(`chat.update failed: ${err.message}`));
    }
  }

  async runViaRuns(model, channel, threadTs, prompt) {
    const started = await this.relayFetch("/v1/runs", {
      method: "POST",
      body: { model, prompt, cwd: process.cwd() },
    });
    const runId = started.run_id;
    const deadline = Date.now() + this.timeoutSec * 1000;
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 2000));
      const rec = await this.relayFetch(`/v1/runs/${runId}`);
      for (const approval of rec.pending_approvals || []) {
        await this.postApprovalCard(channel, threadTs, approval);
      }
      if (rec.status === "completed") return rec.result || "(빈 응답)";
      if (rec.status === "failed" || rec.status === "error") throw new Error(rec.error || "run failed");
    }
    throw new Error("run timed out");
  }

  async connectOnce() {
    const open = await this.slackApi("apps.connections.open", { body: {}, token: this.appToken });
    const wsUrl = open.url;
    this.log("Opening Socket Mode WebSocket");

    await new Promise((resolve) => {
      const ws = new WebSocket(wsUrl);
      this.ws = ws;
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        resolve();
      };
      ws.addEventListener("open", () => this.log("Socket Mode connected"));
      ws.addEventListener("message", async (msg) => {
        let frame;
        try {
          frame = JSON.parse(String(msg.data || ""));
        } catch {
          return;
        }
        if (frame.envelope_id) {
          ws.send(JSON.stringify({ envelope_id: frame.envelope_id }));
        }
        if (frame.type === "disconnect") {
          this.log(`Socket Mode disconnect requested: ${frame.reason || "unknown"}`);
          ws.close();
          finish();
          return;
        }
        if (frame.type === "interactive" && frame.payload) {
          this.handleInteractive(frame.payload).catch((err) => {
            this.log(`handleInteractive failed: ${err.message}`);
          });
        }
        if (frame.type === "events_api" && frame.payload?.event) {
          this.handleEvent(frame.payload.event).catch((err) => {
            this.log(`handleEvent failed: ${err.message}`);
          });
        }
      });
      ws.addEventListener("error", (err) => this.log(`WebSocket error: ${err.message || "unknown"}`));
      ws.addEventListener("close", (ev) => {
        this.log(`WebSocket closed (code=${ev.code})`);
        finish();
      });
    });
  }

  async start() {
    const auth = await this.slackApi("auth.test");
    this.selfUserId = auth.user_id || "";
    this.selfBotId = auth.bot_id || "";
    this.log(`Authenticated as user=${this.selfUserId} bot=${this.selfBotId} (relay=${this.relayUrl})`);
    await this.resolveAllowedUsers();

    let backoffMs = 1000;
    while (!this.stopping) {
      try {
        await this.connectOnce();
        backoffMs = 1000;
      } catch (err) {
        this.log(`Connection failed: ${err.message}`);
      }
      if (this.stopping) break;
      await new Promise((r) => setTimeout(r, backoffMs));
      backoffMs = Math.min(backoffMs * 2, 30000);
    }
  }

  stop() {
    this.stopping = true;
    if (this.ws) this.ws.close();
  }
}

function loadEnvFile(repoRoot) {
  const envPath = path.join(repoRoot, ".env");
  if (!fs.existsSync(envPath)) return {};
  return parseDotEnv(fs.readFileSync(envPath, "utf8"));
}

async function main() {
  const repoRoot = process.env.SILENT_SDK_ROOT || DEFAULT_REPO_ROOT;
  const fileEnv = loadEnvFile(repoRoot);
  const profiles = resolveRelayProfilesConfig({
    env: process.env,
    fileEnv,
    argv: process.argv.slice(2),
  });
  for (const profile of profiles) {
    if (!profile.botToken || !profile.appToken) {
      throw new Error(
        `${profile.tokenPrefix}_SLACK_BOT_TOKEN and ${profile.tokenPrefix}_SLACK_APP_TOKEN are required`
      );
    }
  }

  const relayUrl = process.env.OPEN_AGENT_RELAY_URL || fileEnv.OPEN_AGENT_RELAY_URL || "";
  const relayToken = process.env.OPEN_AGENT_RELAY_TOKEN || fileEnv.OPEN_AGENT_RELAY_TOKEN || "";
  if (!relayUrl || !relayToken) {
    throw new Error("OPEN_AGENT_RELAY_URL and OPEN_AGENT_RELAY_TOKEN are required");
  }

  const bridges = profiles.map((profile) => {
    const { overrideUsers, channelSpec } = resolveAllowedUsersConfig({
      env: process.env,
      fileEnv,
      tokenPrefix: profile.tokenPrefix,
    });
    return new SlackRelayBridge({
      profileName: profile.name,
      botToken: profile.botToken,
      appToken: profile.appToken,
      relayUrl,
      relayToken,
      defaultModel: profile.defaultModel,
      prefixModel: profile.prefixModel,
      channelLimit: Number(process.env.RELAY_SLACK_CHANNEL_LIMIT || fileEnv.RELAY_SLACK_CHANNEL_LIMIT || 12),
      threadLimit: Number(process.env.RELAY_SLACK_THREAD_LIMIT || fileEnv.RELAY_SLACK_THREAD_LIMIT || 20),
      timeoutSec: Number(process.env.RELAY_TIMEOUT_SEC || fileEnv.RELAY_TIMEOUT_SEC || 300),
      allowedUsersOverride: overrideUsers,
      allowedChannelSpec: channelSpec,
    });
  });

  const stopAll = () => bridges.forEach((bridge) => bridge.stop());
  process.on("SIGINT", stopAll);
  process.on("SIGTERM", stopAll);
  console.log(
    `[slack-relay] starting ${bridges.length} bot(s): ${profiles
      .map((p) => `${p.name}(defaultModel=${p.defaultModel || "-"})`)
      .join(", ")}`
  );
  await Promise.all(bridges.map((bridge) => bridge.start()));
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === __filename;
if (isMain) {
  main().catch((err) => {
    console.error(`[fatal] ${err.message}`);
    process.exit(1);
  });
}
