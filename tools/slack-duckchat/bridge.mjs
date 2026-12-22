import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const DEFAULT_REPO_ROOT = path.resolve(__dirname, "..", "..");
const MAX_DUCKCHAT_MESSAGE_LEN = 10000;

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

export function resolveAllowedUsersConfig({ env = process.env, fileEnv = {} } = {}) {
  const overrideRaw = String(
    env.DUCKCHAT_SLACK_ALLOWED_USERS ?? fileEnv.DUCKCHAT_SLACK_ALLOWED_USERS ?? ""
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
  return false;
}

export function extractDuckChatApiResponse(payload) {
  if (!payload || typeof payload !== "object") {
    throw new Error("DuckChat API returned non-object JSON");
  }
  if (payload.success === false) {
    const err = payload.error || {};
    const detail = [err.code, err.message, err.details].filter(Boolean).join(": ");
    throw new Error(detail || "DuckChat API returned success=false");
  }
  const text = String(payload.data?.response ?? "").trim();
  if (!text) {
    throw new Error("DuckChat API returned an empty response");
  }
  return text;
}

export function extractDuckChatCliResponse(stdout) {
  const raw = String(stdout || "").trim();
  if (!raw) {
    throw new Error("duckchat CLI returned empty stdout");
  }
  try {
    const parsed = JSON.parse(raw);
    if (typeof parsed === "string") return parsed.trim();
    if (parsed && typeof parsed === "object") {
      if (parsed.error) {
        const msg = typeof parsed.error === "string" ? parsed.error : parsed.error.message || JSON.stringify(parsed.error);
        throw new Error(`duckchat CLI error: ${msg}`);
      }
      const candidate = parsed.response ?? parsed.data?.response ?? parsed.text ?? parsed.answer ?? "";
      if (String(candidate).trim()) return String(candidate).trim();
    }
  } catch (err) {
    if (err instanceof Error && err.message.startsWith("duckchat CLI error:")) {
      throw err;
    }
  }
  return raw;
}

function replaceMentions(text, resolveName) {
  return String(text || "").replace(/<@([A-Z0-9_]+)>/g, (_, id) => `@${resolveName(id)}`);
}

export function buildDuckChatPrompt({
  channelId,
  threadTs,
  currentTs,
  currentSender,
  currentText,
  channelMessages = [],
  threadMessages = [],
  resolveName = (id) => id,
  maxLength = MAX_DUCKCHAT_MESSAGE_LEN,
}) {
  const header = [
    "You are DuckChat_Bot replying inside a Slack workspace.",
    "Respond concisely in Korean unless the user asks for another language.",
    `Channel: ${channelId}${threadTs ? ` (thread ${threadTs})` : ""}`,
  ].join("\n");

  const currentLine = `Current Message (${currentSender}, ts=${currentTs}):\n${replaceMentions(currentText, resolveName)}`;

  const formatMsgs = (msgs) =>
    msgs
      .slice()
      .sort((a, b) => Number(a.ts || 0) - Number(b.ts || 0))
      .map((m) => {
        const sender = m.user ? resolveName(m.user) : m.username || m.bot_id || "unknown";
        return `${sender}: ${replaceMentions(m.text || "", resolveName)}`;
      });

  const channelLines = formatMsgs(channelMessages.filter((m) => m.ts !== currentTs));
  const threadLines = formatMsgs(threadMessages.filter((m) => m.ts !== currentTs));

  const assemble = (cLines, tLines) => {
    const parts = [header];
    if (cLines.length > 0) {
      parts.push(`Recent Channel Messages:\n${cLines.join("\n")}`);
    }
    if (tLines.length > 0) {
      parts.push(`Current Thread Messages:\n${tLines.join("\n")}`);
    }
    parts.push(currentLine);
    return parts.join("\n\n");
  };

  let prompt = assemble(channelLines, threadLines);
  while (prompt.length > maxLength && channelLines.length > 0) {
    channelLines.shift();
    prompt = assemble(channelLines, threadLines);
  }
  while (prompt.length > maxLength && threadLines.length > 0) {
    threadLines.shift();
    prompt = assemble(channelLines, threadLines);
  }
  if (prompt.length > maxLength) {
    return prompt.slice(0, maxLength);
  }
  return prompt;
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

class SlackDuckChatBridge {
  constructor({
    botToken,
    appToken,
    mode = "api",
    apiUrl = "http://127.0.0.1:8080",
    apiKey = "",
    duckchatBin = "duckchat",
    model = "",
    channelLimit = 15,
    threadLimit = 20,
    timeoutSec = 120,
    allowedUsersOverride = [],
    allowedChannelSpec = "",
  }) {
    this.botToken = botToken;
    this.appToken = appToken;
    this.mode = mode;
    this.apiUrl = apiUrl.replace(/\/+$/, "");
    this.apiKey = apiKey;
    this.duckchatBin = duckchatBin;
    this.model = model;
    this.channelLimit = channelLimit;
    this.threadLimit = threadLimit;
    this.timeoutSec = timeoutSec;
    this.allowedUsersOverride = allowedUsersOverride;
    this.allowedChannelSpec = allowedChannelSpec;
    this.allowedUsers = null;
    this.selfUserId = "";
    this.selfBotId = "";
    this.userCache = new Map();
    this.seenEvents = new Set();
    this.ws = null;
    this.stopping = false;
  }

  log(msg) {
    console.log(`[${new Date().toISOString()}] ${msg}`);
  }

  async slackApi(method, { params = null, body = null, token = this.botToken } = {}) {
    let url = `https://slack.com/api/${method}`;
    if (params) {
      url += `?${new URLSearchParams(params).toString()}`;
    }
    const headers = { Authorization: `Bearer ${token}` };
    let payload;
    if (body !== null) {
      headers["Content-Type"] = "application/json; charset=utf-8";
      payload = JSON.stringify(body);
    }
    const resp = await fetch(url, {
      method: body !== null ? "POST" : "GET",
      headers,
      body: payload,
    });
    const data = await resp.json();
    if (!data.ok) {
      throw new Error(`Slack API ${method} failed: ${data.error || resp.status}`);
    }
    return data;
  }

  async resolveUserName(userId) {
    if (!userId) return "unknown";
    if (this.userCache.has(userId)) return this.userCache.get(userId);
    try {
      const data = await this.slackApi("users.info", { params: { user: userId } });
      const u = data.user || {};
      const name = u.profile?.display_name || u.real_name || u.name || userId;
      this.userCache.set(userId, name);
      return name;
    } catch {
      return userId;
    }
  }

  async resolveAllowedUsers() {
    if (this.allowedUsersOverride.length > 0) {
      this.allowedUsers = new Set(this.allowedUsersOverride);
      this.log(`Allowed users loaded (source=override, users=${this.allowedUsers.size})`);
      return;
    }
    if (!this.allowedChannelSpec) {
      throw new Error(
        "AGENT_SLACK_ALLOWED_CHANNEL is not set or empty (fail closed). " +
          "Set AGENT_SLACK_ALLOWED_CHANNEL (channel ID(s) or 'auto') in root .env, " +
          "or set DUCKCHAT_SLACK_ALLOWED_USERS, or rerun setup, then restart."
      );
    }

    let channelIds = [];
    let source = "explicit";
    if (this.allowedChannelSpec.toLowerCase() === "auto") {
      source = "auto";
      let cursor = "";
      do {
        const params = {
          types: "public_channel,private_channel",
          exclude_archived: "true",
          limit: "200",
        };
        if (cursor) params.cursor = cursor;
        const listResp = await this.slackApi("conversations.list", { params });
        for (const ch of listResp.channels || []) {
          if (ch.is_member && ch.id && !channelIds.includes(ch.id)) {
            channelIds.push(ch.id);
          }
        }
        cursor = String(listResp.response_metadata?.next_cursor || "").trim();
      } while (cursor);
      if (channelIds.length === 0) {
        throw new Error("AGENT_SLACK_ALLOWED_CHANNEL=auto found 0 member channels (fail closed)");
      }
    } else {
      channelIds = this.allowedChannelSpec
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      if (channelIds.length === 0) {
        throw new Error(
          `AGENT_SLACK_ALLOWED_CHANNEL is empty after parsing '${this.allowedChannelSpec}' (fail closed). ` +
            "Set AGENT_SLACK_ALLOWED_CHANNEL (channel ID(s) or 'auto') in root .env or rerun setup, then restart."
        );
      }
    }

    const memberIds = new Set();
    for (const chId of channelIds) {
      const memResp = await this.slackApi("conversations.members", {
        params: { channel: chId },
      });
      for (const uid of memResp.members || []) {
        if (uid) memberIds.add(uid);
      }
    }

    const allowed = new Set();
    for (const uid of memberIds) {
      const userResp = await this.slackApi("users.info", { params: { user: uid } });
      if (isAllowedByARule(userResp.user, this.selfUserId)) {
        allowed.add(uid);
      }
    }
    if (allowed.size === 0) {
      throw new Error(`No allowed users found via A-rule for channels: ${channelIds.join(",")}`);
    }
    this.allowedUsers = allowed;
    this.log(`Allowed users resolved via A-rule (source=${source}, users=${allowed.size}, channels=${channelIds.length})`);
  }

  async askDuckChatApi(prompt) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutSec * 1000);
    try {
      const headers = { "Content-Type": "application/json" };
      if (this.apiKey) headers["X-API-Key"] = this.apiKey;
      const body = { message: prompt };
      if (this.model) body.model = this.model;
      const resp = await fetch(`${this.apiUrl}/api/v1/chat`, {
        method: "POST",
        headers,
        body: JSON.stringify(body),
        signal: controller.signal,
      });
      const json = await resp.json();
      if (!resp.ok) {
        const errMsg = json?.error?.message || json?.message || `HTTP ${resp.status}`;
        throw new Error(`DuckChat API failed (${resp.status}): ${errMsg}`);
      }
      return extractDuckChatApiResponse(json);
    } finally {
      clearTimeout(timer);
    }
  }

  askDuckChatCli(prompt) {
    return new Promise((resolve, reject) => {
      const args = ["--prompt", "-", "--json"];
      if (this.model) args.push("--model", this.model);

      const child = spawn(this.duckchatBin, args, {
        stdio: ["pipe", "pipe", "pipe"],
      });

      let stdout = "";
      let stderr = "";
      let settled = false;
      const timer = setTimeout(() => {
        if (settled) return;
        settled = true;
        child.kill();
        reject(new Error(`duckchat CLI timed out after ${this.timeoutSec}s`));
      }, this.timeoutSec * 1000);

      child.stdout.on("data", (chunk) => {
        stdout += chunk.toString("utf8");
      });
      child.stderr.on("data", (chunk) => {
        stderr += chunk.toString("utf8");
      });
      child.on("error", (err) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        reject(err);
      });
      child.on("close", (code) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        if (code !== 0) {
          reject(new Error(`duckchat CLI exited with code ${code}: ${stderr.trim() || stdout.trim()}`));
          return;
        }
        try {
          resolve(extractDuckChatCliResponse(stdout));
        } catch (err) {
          reject(err);
        }
      });

      child.stdin.write(prompt, "utf8");
      child.stdin.end();
    });
  }

  async askDuckChat(prompt) {
    if (this.mode === "cli") {
      return this.askDuckChatCli(prompt);
    }
    return this.askDuckChatApi(prompt);
  }

  async handleEvent(event) {
    if (!shouldHandleSlackEvent(event, this.selfUserId, this.selfBotId, this.allowedUsers)) {
      return;
    }
    const eventKey = `${event.channel}:${event.ts}`;
    if (this.seenEvents.has(eventKey)) return;
    this.seenEvents.add(eventKey);
    if (this.seenEvents.size > 500) {
      const oldest = this.seenEvents.values().next().value;
      this.seenEvents.delete(oldest);
    }

    const threadTs = event.thread_ts || event.ts;
    this.log(`Handling ${event.type} in ${event.channel} (ts=${event.ts}, mode=${this.mode})`);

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

    const prompt = buildDuckChatPrompt({
      channelId: event.channel,
      threadTs: event.thread_ts || "",
      currentTs: event.ts,
      currentSender: resolveName(event.user),
      currentText: event.text || "",
      channelMessages,
      threadMessages,
      resolveName,
    });

    let answer;
    try {
      answer = await this.askDuckChat(prompt);
    } catch (err) {
      this.log(`DuckChat error: ${err.message}`);
      answer = `처리 중 오류가 발생했습니다: ${err.message}`;
    }

    for (const chunk of splitSlackMessage(answer)) {
      await this.slackApi("chat.postMessage", {
        body: {
          channel: event.channel,
          thread_ts: threadTs,
          text: chunk,
        },
      });
    }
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
      ws.addEventListener("open", () => {
        this.log("Socket Mode connected");
      });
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
        if (frame.type === "events_api" && frame.payload?.event) {
          this.handleEvent(frame.payload.event).catch((err) => {
            this.log(`handleEvent failed: ${err.message}`);
          });
        }
      });
      ws.addEventListener("error", (err) => {
        this.log(`WebSocket error: ${err.message || "unknown"}`);
      });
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
    this.log(`Authenticated as user=${this.selfUserId} bot=${this.selfBotId} (mode=${this.mode})`);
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
    if (this.ws) {
      this.ws.close();
    }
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
  const botToken = process.env.DUCKCHAT_SLACK_BOT_TOKEN || fileEnv.DUCKCHAT_SLACK_BOT_TOKEN || "";
  const appToken = process.env.DUCKCHAT_SLACK_APP_TOKEN || fileEnv.DUCKCHAT_SLACK_APP_TOKEN || "";
  if (!botToken || !appToken) {
    throw new Error("DUCKCHAT_SLACK_BOT_TOKEN and DUCKCHAT_SLACK_APP_TOKEN are required");
  }

  const mode = String(process.env.DUCKCHAT_MODE || fileEnv.DUCKCHAT_MODE || "api").toLowerCase();
  if (mode !== "api" && mode !== "cli") {
    throw new Error(`Invalid DUCKCHAT_MODE='${mode}' (expected 'api' or 'cli')`);
  }

  const { overrideUsers, channelSpec } = resolveAllowedUsersConfig({
    env: process.env,
    fileEnv,
  });

  const bridge = new SlackDuckChatBridge({
    botToken,
    appToken,
    mode,
    apiUrl: process.env.DUCKCHAT_API_URL || fileEnv.DUCKCHAT_API_URL || "http://127.0.0.1:8080",
    apiKey: process.env.DUCKCHAT_API_KEY || fileEnv.DUCKCHAT_API_KEY || "",
    duckchatBin: process.env.DUCKCHAT_BIN || fileEnv.DUCKCHAT_BIN || "duckchat",
    model: process.env.DUCKCHAT_MODEL || fileEnv.DUCKCHAT_MODEL || "",
    channelLimit: Number(process.env.DUCKCHAT_SLACK_CHANNEL_LIMIT || fileEnv.DUCKCHAT_SLACK_CHANNEL_LIMIT || 15),
    threadLimit: Number(process.env.DUCKCHAT_SLACK_THREAD_LIMIT || fileEnv.DUCKCHAT_SLACK_THREAD_LIMIT || 20),
    timeoutSec: Number(process.env.DUCKCHAT_TIMEOUT_SEC || fileEnv.DUCKCHAT_TIMEOUT_SEC || 120),
    allowedUsersOverride: overrideUsers,
    allowedChannelSpec: channelSpec,
  });

  process.on("SIGINT", () => bridge.stop());
  process.on("SIGTERM", () => bridge.stop());
  await bridge.start();
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === __filename;
if (isMain) {
  main().catch((err) => {
    console.error(`[fatal] ${err.message}`);
    process.exit(1);
  });
}
