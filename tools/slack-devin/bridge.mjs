import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const DEFAULT_REPO_ROOT = path.resolve(__dirname, "..", "..");
const MAX_PROMPT_LEN = 32000;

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
    env.DEVIN_SLACK_ALLOWED_USERS ?? fileEnv.DEVIN_SLACK_ALLOWED_USERS ?? ""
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

export function replaceMentions(text, resolveName = (id) => id) {
  return String(text || "").replace(/<@([A-Z0-9_]+)>/g, (_, id) => `@${resolveName(id)}`);
}

export function buildDevinPrompt({
  channelId,
  threadTs,
  currentTs,
  currentSender,
  currentText,
  channelMessages = [],
  threadMessages = [],
  resolveName = (id) => id,
  maxLength = MAX_PROMPT_LEN,
}) {
  const header = [
    "You are Devin_Bot (Devin CLI) replying inside a Slack workspace.",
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

export function buildDevinArgs({
  promptFile,
  model = "",
  permissionMode = "normal",
  respectWorkspaceTrust = false,
  cloud = false,
  sessionContinue = false,
  extraArgs = [],
}) {
  if (!promptFile) {
    throw new Error("promptFile is required for Devin CLI headless execution");
  }
  const args = ["-p", "--prompt-file", promptFile];
  if (model) {
    args.push("--model", model);
  }
  if (permissionMode) {
    args.push("--permission-mode", permissionMode);
  }
  if (respectWorkspaceTrust === false) {
    args.push("--respect-workspace-trust", "false");
  } else if (respectWorkspaceTrust === true) {
    args.push("--respect-workspace-trust", "true");
  }
  if (cloud) {
    args.push("--cloud");
  }
  if (sessionContinue) {
    args.push("--continue");
  }
  for (const arg of extraArgs) {
    if (arg) args.push(arg);
  }
  return args;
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

function stripAnsi(text) {
  return String(text || "").replace(/\x1B\[[0-9;]*[A-Za-z]/g, "");
}

class SlackDevinBridge {
  constructor({
    botToken,
    appToken,
    devinBin = "devin",
    workDir = DEFAULT_REPO_ROOT,
    model = "",
    permissionMode = "normal",
    respectWorkspaceTrust = false,
    cloud = false,
    channelLimit = 15,
    threadLimit = 20,
    timeoutSec = 300,
    allowedUsersOverride = [],
    allowedChannelSpec = "",
  }) {
    this.botToken = botToken;
    this.appToken = appToken;
    this.devinBin = devinBin;
    this.workDir = workDir;
    this.model = model;
    this.permissionMode = permissionMode;
    this.respectWorkspaceTrust = respectWorkspaceTrust;
    this.cloud = cloud;
    this.channelLimit = channelLimit;
    this.threadLimit = threadLimit;
    this.timeoutSec = timeoutSec;
    this.allowedUsersOverride = allowedUsersOverride;
    this.allowedChannelSpec = allowedChannelSpec;

    this.selfUserId = "";
    this.selfBotId = "";
    this.allowedUsers = new Set();
    this.userCache = new Map();
    this.seenEvents = new Set();
    this.threadQueues = new Map();
    this.ws = null;
    this.stopping = false;
  }

  log(msg) {
    console.log(`[slack-devin ${new Date().toISOString()}] ${msg}`);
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
        "AGENT_SLACK_ALLOWED_CHANNEL is not set (fail closed). Set AGENT_SLACK_ALLOWED_CHANNEL=auto or channel IDs, or DEVIN_SLACK_ALLOWED_USERS."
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

  async runDevinCli(prompt) {
    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "slack-devin-"));
    const promptFile = path.join(tmpDir, "prompt.txt");
    fs.writeFileSync(promptFile, prompt, "utf8");

    const args = buildDevinArgs({
      promptFile,
      model: this.model,
      permissionMode: this.permissionMode,
      respectWorkspaceTrust: this.respectWorkspaceTrust,
      cloud: this.cloud,
    });

    try {
      const output = await new Promise((resolve, reject) => {
        const isWin = process.platform === "win32";
        const child = spawn(this.devinBin, args, {
          cwd: this.workDir,
          stdio: ["ignore", "pipe", "pipe"],
          shell: isWin && /\.(cmd|bat)$/i.test(this.devinBin),
          windowsHide: true,
        });

        let stdout = "";
        let stderr = "";
        let finished = false;
        let timedOut = false;

        const timer = setTimeout(() => {
          if (finished) return;
          timedOut = true;
          this.log(`Devin CLI timed out after ${this.timeoutSec}s, terminating`);
          try {
            child.kill("SIGTERM");
          } catch {}
          setTimeout(() => {
            if (!finished) {
              try {
                child.kill("SIGKILL");
              } catch {}
            }
          }, 3000).unref();
        }, Math.max(10, this.timeoutSec) * 1000);

        child.stdout.on("data", (chunk) => {
          stdout += chunk.toString("utf8");
        });
        child.stderr.on("data", (chunk) => {
          stderr += chunk.toString("utf8");
        });
        child.on("error", (err) => {
          finished = true;
          clearTimeout(timer);
          reject(new Error(`Failed to spawn '${this.devinBin}': ${err.message}`));
        });
        child.on("close", (code) => {
          finished = true;
          clearTimeout(timer);
          if (timedOut) {
            reject(new Error(`Devin CLI timed out after ${this.timeoutSec}s`));
            return;
          }
          const cleanOut = stripAnsi(stdout).trim();
          const cleanErr = stripAnsi(stderr).trim();
          if (code !== 0) {
            const detail = cleanErr || cleanOut || `exit code ${code}`;
            reject(new Error(`Devin CLI failed (code=${code}): ${detail.slice(0, 800)}`));
            return;
          }
          resolve(cleanOut || cleanErr || "(빈 응답)");
        });
      });
      return output;
    } finally {
      try {
        fs.rmSync(tmpDir, { recursive: true, force: true });
      } catch {}
    }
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

    return this.enqueueThread(threadKey, async () => {
      this.log(`Handling ${event.type} in ${event.channel} (ts=${event.ts})`);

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

      const prompt = buildDevinPrompt({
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
        answer = await this.runDevinCli(prompt);
      } catch (err) {
        this.log(`Devin CLI error: ${err.message}`);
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
    });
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
    this.log(`Authenticated as user=${this.selfUserId} bot=${this.selfBotId}`);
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
  const botToken = process.env.DEVIN_SLACK_BOT_TOKEN || fileEnv.DEVIN_SLACK_BOT_TOKEN || "";
  const appToken = process.env.DEVIN_SLACK_APP_TOKEN || fileEnv.DEVIN_SLACK_APP_TOKEN || "";
  if (!botToken || !appToken) {
    throw new Error("DEVIN_SLACK_BOT_TOKEN and DEVIN_SLACK_APP_TOKEN are required");
  }

  const { overrideUsers, channelSpec } = resolveAllowedUsersConfig({
    env: process.env,
    fileEnv,
  });

  const trustRaw = String(
    process.env.DEVIN_RESPECT_WORKSPACE_TRUST ?? fileEnv.DEVIN_RESPECT_WORKSPACE_TRUST ?? "false"
  ).toLowerCase();
  const cloudRaw = String(process.env.DEVIN_CLOUD ?? fileEnv.DEVIN_CLOUD ?? "false").toLowerCase();

  const bridge = new SlackDevinBridge({
    botToken,
    appToken,
    devinBin: process.env.DEVIN_BIN || fileEnv.DEVIN_BIN || "devin",
    workDir: process.env.DEVIN_WORKDIR || fileEnv.DEVIN_WORKDIR || repoRoot,
    model: process.env.DEVIN_MODEL || fileEnv.DEVIN_MODEL || "",
    permissionMode: process.env.DEVIN_PERMISSION_MODE || fileEnv.DEVIN_PERMISSION_MODE || "normal",
    respectWorkspaceTrust: trustRaw === "true" || trustRaw === "1",
    cloud: cloudRaw === "true" || cloudRaw === "1",
    channelLimit: Number(process.env.DEVIN_SLACK_CHANNEL_LIMIT || fileEnv.DEVIN_SLACK_CHANNEL_LIMIT || 15),
    threadLimit: Number(process.env.DEVIN_SLACK_THREAD_LIMIT || fileEnv.DEVIN_SLACK_THREAD_LIMIT || 20),
    timeoutSec: Number(process.env.DEVIN_TIMEOUT_SEC || fileEnv.DEVIN_TIMEOUT_SEC || 300),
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
