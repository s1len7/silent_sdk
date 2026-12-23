import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawn, execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const DEFAULT_REPO_ROOT = path.resolve(__dirname, "..", "..");

export function parseDotEnv(content) {
  const map = {};
  for (const raw of content.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const cleaned = line.replace(/^export\s+/, "");
    const idx = cleaned.indexOf("=");
    if (idx < 1) continue;
    const key = cleaned.slice(0, idx).trim();
    let val = cleaned.slice(idx + 1).trim();
    if (
      val.length >= 2 &&
      ((val.startsWith('"') && val.endsWith('"')) ||
        (val.startsWith("'") && val.endsWith("'")))
    ) {
      val = val.slice(1, -1);
    }
    map[key] = val;
  }
  return map;
}

export function isAllowedByARule(user, selfUserId) {
  if (!user || typeof user !== "object") return false;
  if (user.deleted === true) return false;
  if (user.id === "USLACKBOT") return false;
  if (selfUserId && user.id === selfUserId) return false;
  return Boolean(user.is_bot || user.is_owner || user.is_admin);
}

export function resolveAllowedUsersConfig({ env = process.env, fileEnv = {} } = {}) {
  const overrideRaw = String(
    env.CLINE_SLACK_ALLOWED_USERS ?? fileEnv.CLINE_SLACK_ALLOWED_USERS ?? ""
  ).trim();
  const overrideUsers = overrideRaw
    ? overrideRaw
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean)
    : [];
  const channelSpec = String(
    env.AGENT_SLACK_ALLOWED_CHANNEL ??
      fileEnv.AGENT_SLACK_ALLOWED_CHANNEL ??
      env.HERMES_SLACK_ALLOWED_CHANNEL ??
      fileEnv.HERMES_SLACK_ALLOWED_CHANNEL ??
      ""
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

export function extractRunResultText(ndjsonOutput) {
  let runResultText = "";
  let doneEventText = "";
  for (const raw of String(ndjsonOutput || "").split(/\r?\n/)) {
    const line = raw.trim();
    if (!line.startsWith("{")) continue;
    let obj;
    try {
      obj = JSON.parse(line);
    } catch {
      continue;
    }
    if (obj.type === "run_result" && typeof obj.text === "string" && obj.text.trim()) {
      runResultText = obj.text.trim();
    } else if (
      obj.type === "agent_event" &&
      obj.event &&
      obj.event.type === "done" &&
      typeof obj.event.text === "string" &&
      obj.event.text.trim()
    ) {
      doneEventText = obj.event.text.trim();
    }
  }
  return runResultText || doneEventText;
}

export function replaceUserMentions(text, resolveName) {
  if (!text) return "";
  return String(text).replace(/<@([A-Z0-9]+)>/g, (_, uid) => `@${resolveName(uid)}`);
}

export function buildClinePrompt({
  channelId,
  threadTs,
  currentTs,
  currentSender,
  currentText,
  channelMessages,
  threadMessages,
  resolveName,
}) {
  const formatLine = (m) => {
    const who =
      (m.bot_profile && m.bot_profile.name) ||
      m.username ||
      (m.user ? resolveName(m.user) : "unknown");
    const body = replaceUserMentions(m.text || "", resolveName)
      .replace(/\r?\n/g, " ")
      .slice(0, 600);
    return `- [${m.ts}] ${who}: ${body}`;
  };

  const parts = [
    "You are Cline_Bot replying in Slack.",
    `Channel: ${channelId}${threadTs ? ` | Thread: ${threadTs}` : " | Top-level message"}`,
    "Below is the automatically fetched Slack context so you do not need to re-fetch history unless more older messages are needed.",
    "",
  ];

  if (channelMessages && channelMessages.length > 0) {
    parts.push("### Recent Channel Messages (oldest to newest)");
    for (const m of channelMessages) {
      parts.push(formatLine(m));
    }
    parts.push("");
  }

  if (threadMessages && threadMessages.length > 0) {
    parts.push("### Current Thread Messages (oldest to newest)");
    for (const m of threadMessages) {
      parts.push(formatLine(m));
    }
    parts.push("");
  }

  parts.push("### Current Request to Cline_Bot");
  parts.push(
    `Sender: ${currentSender} | ts: ${currentTs}\nMessage: ${replaceUserMentions(
      currentText,
      resolveName
    )}`
  );
  parts.push("");
  parts.push(
    "Instructions: Answer concisely in Korean (unless requested otherwise). Output only your final Slack reply without intermediate narration."
  );

  return parts.join("\n");
}

export function splitSlackMessage(text, maxLen = 3900) {
  const str = String(text || "").trim();
  if (!str) return [];
  if (str.length <= maxLen) return [str];
  const chunks = [];
  let rest = str;
  while (rest.length > maxLen) {
    let cut = rest.lastIndexOf("\n", maxLen);
    if (cut < Math.floor(maxLen * 0.5)) cut = maxLen;
    chunks.push(rest.slice(0, cut).trimEnd());
    rest = rest.slice(cut).trimStart();
  }
  if (rest) chunks.push(rest);
  return chunks;
}

// Windows 명령줄 길이 제한(약 32767자)에 걸리지 않게 프롬프트를 줄인다.
// 앞부분의 지시와 뒷부분의 현재 요청을 남기고 중간 맥락만 생략한다.
export function truncatePromptForArg(prompt, maxLen = 24000) {
  const str = String(prompt || "");
  // Node가 인자를 인용할 때 큰따옴표와 역슬래시가 늘어나므로 그만큼 여유를 둔다.
  const escapedLen = (s) =>
    s.length + (s.match(/["\\]/g) || []).length;
  if (escapedLen(str) <= maxLen) return str;
  const marker = "\n[... older Slack context omitted ...]\n";
  const headLen = Math.min(4000, Math.floor(maxLen / 4));
  let tailLen = Math.max(0, maxLen - headLen - marker.length);
  let trimmed =
    str.slice(0, headLen) + marker + str.slice(str.length - tailLen);
  while (escapedLen(trimmed) > maxLen && tailLen > 0) {
    tailLen = Math.max(0, tailLen - Math.ceil((escapedLen(trimmed) - maxLen) / 2));
    trimmed =
      str.slice(0, headLen) + marker + str.slice(str.length - tailLen);
  }
  return trimmed;
}

class SlackBridge {
  constructor({
    repoRoot,
    botToken,
    appToken,
    channelLimit,
    threadLimit,
    timeoutSec,
    allowedUsersOverride = [],
    allowedChannelSpec = "",
  }) {
    this.repoRoot = repoRoot;
    this.botToken = botToken;
    this.appToken = appToken;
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
    this.queues = new Map();
    this.stopping = false;
    this.ws = null;
  }

  log(msg) {
    const stamp = new Date().toISOString();
    process.stderr.write(`[${stamp}] ${msg}\n`);
  }

  async slackApi(method, { token = this.botToken, params = null, body = null } = {}) {
    let url = `https://slack.com/api/${method}`;
    const headers = { Authorization: `Bearer ${token}` };
    const opts = { method: body ? "POST" : "GET", headers };
    if (params) {
      url += "?" + new URLSearchParams(params).toString();
    }
    if (body) {
      headers["Content-Type"] = "application/json; charset=utf-8";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(url, opts);
    const data = await res.json();
    if (!data.ok) {
      throw new Error(`Slack API ${method} failed: ${data.error || "unknown_error"}`);
    }
    return data;
  }

  async resolveUserName(userId) {
    if (!userId) return "unknown";
    if (this.userCache.has(userId)) return this.userCache.get(userId);
    try {
      const data = await this.slackApi("users.info", { params: { user: userId } });
      const u = data.user || {};
      const name =
        (u.profile && (u.profile.display_name || u.profile.real_name)) ||
        u.real_name ||
        u.name ||
        userId;
      this.userCache.set(userId, name);
      return name;
    } catch {
      this.userCache.set(userId, userId);
      return userId;
    }
  }

  rememberEvent(channel, ts) {
    const key = `${channel}:${ts}`;
    if (this.seenEvents.has(key)) return false;
    this.seenEvents.add(key);
    if (this.seenEvents.size > 500) {
      const first = this.seenEvents.values().next().value;
      this.seenEvents.delete(first);
    }
    return true;
  }

  enqueue(key, fn) {
    const prev = this.queues.get(key) || Promise.resolve();
    const next = prev
      .then(fn)
      .catch((err) => this.log(`Queue error (${key}): ${err.message}`))
      .finally(() => {
        if (this.queues.get(key) === next) {
          this.queues.delete(key);
        }
      });
    this.queues.set(key, next);
  }

  resolveWindowsClineBin() {
    const candidates = [];
    if (process.env.APPDATA) {
      candidates.push(
        path.join(process.env.APPDATA, "npm", "node_modules", "cline", "bin", "cline")
      );
    }
    try {
      const out = execFileSync("where.exe", ["cline.cmd"], {
        encoding: "utf8",
        windowsHide: true,
        timeout: 3000,
      });
      for (const line of out.split(/\r?\n/)) {
        const trimmed = line.trim();
        if (trimmed) {
          candidates.push(
            path.join(path.dirname(trimmed), "node_modules", "cline", "bin", "cline")
          );
        }
      }
    } catch {}
    for (const c of candidates) {
      if (c && fs.existsSync(c)) return c;
    }
    return "";
  }

  runClineHeadless(prompt) {
    return new Promise((resolve, reject) => {
      const args = [
        "--json",
        "--auto-approve",
        "true",
        "--cwd",
        this.repoRoot,
      ];
      if (this.timeoutSec > 0) {
        args.push("--timeout", String(this.timeoutSec));
      }
      // Windows의 Cline 바이너리는 pipe와 파일 fd 모두 piped stdin으로
      // 인식하지 못해 JSON 모드가 프롬프트 없음으로 종료한다(2026-12-23 실측).
      // 그래서 프롬프트를 위치 인자로 넘긴다. shell을 거치면 Slack 본문이
      // 명령으로 해석될 수 있어 shell fallback은 두지 않는다.
      args.push(truncatePromptForArg(prompt));
      const isWin = process.platform === "win32";
      let cmd = "cline";
      let cmdArgs = args;

      if (isWin) {
        const clineBin = this.resolveWindowsClineBin();
        if (!clineBin) {
          reject(
            new Error(
              "cline bin not found under APPDATA npm; refusing shell fallback for prompt argument"
            )
          );
          return;
        }
        cmd = process.execPath;
        cmdArgs = [clineBin, ...args];
      }

      const child = spawn(cmd, cmdArgs, {
        cwd: this.repoRoot,
        shell: false,
        windowsHide: true,
        stdio: ["ignore", "pipe", "pipe"],
      });

      let stdout = "";
      let stderr = "";
      child.stdout.on("data", (chunk) => {
        stdout += chunk.toString("utf8");
      });
      child.stderr.on("data", (chunk) => {
        stderr += chunk.toString("utf8");
      });
      let watchdog = null;
      if (Number.isFinite(this.timeoutSec) && this.timeoutSec > 0) {
        watchdog = setTimeout(
          () => child.kill(),
          (this.timeoutSec + 60) * 1000
        );
        watchdog.unref?.();
      }
      child.on("error", (err) => {
        if (watchdog) clearTimeout(watchdog);
        reject(err);
      });
      child.on("close", (code) => {
        if (watchdog) clearTimeout(watchdog);
        const text = extractRunResultText(stdout);
        if (text) {
          resolve(text);
          return;
        }
        reject(
          new Error(
            `cline exited with code ${code}; stderr=${stderr.slice(0, 300)}`
          )
        );
      });

    });
  }

  async handleEvent(event) {
    if (!shouldHandleSlackEvent(event, this.selfUserId, this.selfBotId, this.allowedUsers)) return;
    if (!this.rememberEvent(event.channel, event.ts)) return;

    const replyThreadTs = event.thread_ts || event.ts;
    const queueKey = `${event.channel}:${replyThreadTs}`;

    this.enqueue(queueKey, async () => {
      this.log(`Handling ${event.type} in ${event.channel} ts=${event.ts}`);
      let channelMessages = [];
      let threadMessages = [];

      try {
        const hist = await this.slackApi("conversations.history", {
          params: { channel: event.channel, limit: String(this.channelLimit) },
        });
        channelMessages = (hist.messages || []).slice().reverse();
      } catch (err) {
        this.log(`conversations.history error: ${err.message}`);
      }

      if (event.thread_ts) {
        try {
          const rep = await this.slackApi("conversations.replies", {
            params: {
              channel: event.channel,
              ts: event.thread_ts,
              limit: String(this.threadLimit),
            },
          });
          threadMessages = rep.messages || [];
        } catch (err) {
          this.log(`conversations.replies error: ${err.message}`);
        }
      }

      const uids = new Set();
      if (event.user) uids.add(event.user);
      for (const m of [...channelMessages, ...threadMessages]) {
        if (m.user) uids.add(m.user);
        for (const match of String(m.text || "").matchAll(/<@([A-Z0-9]+)>/g)) {
          uids.add(match[1]);
        }
      }
      for (const match of String(event.text || "").matchAll(/<@([A-Z0-9]+)>/g)) {
        uids.add(match[1]);
      }
      await Promise.all([...uids].map((u) => this.resolveUserName(u)));

      const resolveName = (uid) => this.userCache.get(uid) || uid;
      const currentSender = await this.resolveUserName(event.user);
      const prompt = buildClinePrompt({
        channelId: event.channel,
        threadTs: event.thread_ts || "",
        currentTs: event.ts,
        currentSender,
        currentText: event.text || "",
        channelMessages,
        threadMessages,
        resolveName,
      });

      let replyText = "";
      try {
        replyText = await this.runClineHeadless(prompt);
      } catch (err) {
        this.log(`cline run failed: ${err.message}`);
        replyText = `Slack bridge error: ${err.message}`;
      }

      const chunks = splitSlackMessage(replyText);
      for (const chunk of chunks) {
        await this.slackApi("chat.postMessage", {
          body: {
            channel: event.channel,
            thread_ts: replyThreadTs,
            text: chunk,
          },
        });
      }
    });
  }

  async connectOnce() {
    const open = await this.slackApi("apps.connections.open", {
      token: this.appToken,
      body: {},
    });
    const wssUrl = open.url;
    if (!wssUrl) throw new Error("apps.connections.open did not return url");

    await new Promise((resolve, reject) => {
      const ws = new WebSocket(wssUrl);
      this.ws = ws;
      let settled = false;
      const finish = (err) => {
        if (settled) return;
        settled = true;
        this.ws = null;
        if (err) reject(err);
        else resolve();
      };

      ws.addEventListener("open", () => {
        this.log("Socket Mode connected");
      });

      ws.addEventListener("message", (msgEvent) => {
        let frame;
        try {
          frame = JSON.parse(String(msgEvent.data || "{}"));
        } catch {
          return;
        }
        if (frame.envelope_id) {
          try {
            ws.send(JSON.stringify({ envelope_id: frame.envelope_id }));
          } catch (err) {
            this.log(`ACK failed: ${err.message}`);
          }
        }
        if (frame.type === "disconnect") {
          this.log("Received disconnect frame; reconnecting");
          try {
            ws.close();
          } catch {}
          return;
        }
        if (frame.type === "events_api" && frame.payload && frame.payload.event) {
          this.handleEvent(frame.payload.event);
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
          "or set CLINE_SLACK_ALLOWED_USERS, or rerun setup, then restart."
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
        cursor = (listResp.response_metadata && listResp.response_metadata.next_cursor || "").trim();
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

  async start() {
    const auth = await this.slackApi("auth.test");
    this.selfUserId = auth.user_id || "";
    this.selfBotId = auth.bot_id || "";
    this.log(`Authenticated as user=${this.selfUserId} bot=${this.selfBotId}`);
    await this.resolveAllowedUsers();

    let backoffMs = 1000;
    while (!this.stopping) {
      try {
        await this.connectOnce();
        backoffMs = 1000;
      } catch (err) {
        this.log(`Connection error: ${err.message}`);
      }
      if (this.stopping) break;
      await new Promise((r) => setTimeout(r, backoffMs));
      backoffMs = Math.min(backoffMs * 2, 30000);
    }
  }

  stop() {
    this.stopping = true;
    if (this.ws) {
      try {
        this.ws.close();
      } catch {}
    }
  }
}

function main() {
  const repoRoot = process.env.SILENT_SDK_ROOT || DEFAULT_REPO_ROOT;
  const envPath = path.join(repoRoot, ".env");
  const fileEnv = fs.existsSync(envPath)
    ? parseDotEnv(fs.readFileSync(envPath, "utf8"))
    : {};

  const botToken =
    process.env.CLINE_SLACK_BOT_TOKEN || fileEnv.CLINE_SLACK_BOT_TOKEN || "";
  const appToken =
    process.env.CLINE_SLACK_APP_TOKEN || fileEnv.CLINE_SLACK_APP_TOKEN || "";

  if (!botToken || !appToken) {
    process.stderr.write(
      "Missing CLINE_SLACK_BOT_TOKEN or CLINE_SLACK_APP_TOKEN in .env\n"
    );
    process.exit(1);
  }

  const channelLimit = Number(
    process.env.CLINE_BRIDGE_CHANNEL_LIMIT ||
      fileEnv.CLINE_BRIDGE_CHANNEL_LIMIT ||
      15
  );
  const threadLimit = Number(
    process.env.CLINE_BRIDGE_THREAD_LIMIT ||
      fileEnv.CLINE_BRIDGE_THREAD_LIMIT ||
      30
  );
  const timeoutSecRaw = Number(
    process.env.CLINE_BRIDGE_TIMEOUT_SEC ||
      fileEnv.CLINE_BRIDGE_TIMEOUT_SEC ||
      300
  );
  const timeoutSec =
    Number.isFinite(timeoutSecRaw) && timeoutSecRaw > 0
      ? timeoutSecRaw
      : 300;

  const { overrideUsers, channelSpec } = resolveAllowedUsersConfig({
    env: process.env,
    fileEnv,
  });

  const bridge = new SlackBridge({
    repoRoot,
    botToken,
    appToken,
    channelLimit,
    threadLimit,
    timeoutSec,
    allowedUsersOverride: overrideUsers,
    allowedChannelSpec: channelSpec,
  });

  process.on("SIGINT", () => bridge.stop());
  process.on("SIGTERM", () => bridge.stop());

  bridge.start().catch((err) => {
    process.stderr.write(`Fatal bridge error: ${err.message}\n`);
    process.exit(1);
  });
}

if (process.argv[1] && path.resolve(process.argv[1]) === __filename) {
  main();
}
