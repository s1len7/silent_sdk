// Cloudflare Email Routing → Webhook Worker 뼈대.
// 받은 메일의 메타데이터와 짧은 텍스트 미리보기만 뽑아 서명된 JSON 웹훅으로 POST한다.
// 비밀값은 Worker secret에만 두며 저장소·로그에 남기지 않는다.
// Telemetry: none. Ads: none.

const SCHEMA_VERSION = 1;
const DEFAULT_PREVIEW_MAX_CHARS = 500;
const DEFAULT_RAW_SCAN_MAX_BYTES = 64 * 1024;
const DEFAULT_WEBHOOK_TIMEOUT_MS = 10_000;
const MIN_WEBHOOK_TIMEOUT_MS = 100;
const MAX_WEBHOOK_TIMEOUT_MS = 30_000;
const MAX_PREVIEW_CHARS = 20_000;
const MIN_RAW_SCAN_BYTES = 1024;
const MAX_RAW_SCAN_BYTES = 1024 * 1024;
const MAX_SUBJECT_CHARS = 1000;
const MAX_ID_CHARS = 500;
const MAX_ADDRESS_CHARS = 320;
const MAX_FILENAME_CHARS = 255;
const MAX_CONTENT_TYPE_CHARS = 120;
const MAX_ATTACHMENTS = 20;
const USER_AGENT = "email-push-webhook/1.0";

const UTF8_ENCODER = new TextEncoder();
const UTF8_DECODER = new TextDecoder("utf-8");

export default {
  async email(message, env, ctx) {
    const config = readConfig(env);
    const receivedAt = new Date().toISOString();
    const from = truncate(normalizeAddress(message.from), MAX_ADDRESS_CHARS);
    const to = truncate(normalizeAddress(message.to), MAX_ADDRESS_CHARS);
    const subject = truncate(readHeader(message, "subject"), MAX_SUBJECT_CHARS);
    const messageId = truncate(readHeader(message, "message-id"), MAX_ID_CHARS);
    const date = truncate(readHeader(message, "date"), MAX_ID_CHARS);
    const size = Number.isFinite(message.rawSize) ? message.rawSize : 0;

    logEvent("info", "email_received", "email received", {
      message_id: messageId,
      size,
    });

    if (!isAllowed(from, config.allowedFrom)) {
      logEvent("warn", "email_rejected", "sender not allowed", {
        reason: "sender_not_allowed",
      });
      message.setReject("Sender not allowed");
      return;
    }
    if (!isAllowed(to, config.allowedTo)) {
      logEvent("warn", "email_rejected", "recipient not allowed", {
        reason: "recipient_not_allowed",
      });
      message.setReject("Recipient not allowed");
      return;
    }

    let scan = {
      previewEnabled: config.previewMaxChars > 0,
      preview: "",
      previewTruncated: false,
      attachments: [],
      attachmentsTruncated: false,
      rawTruncated: false,
    };
    if (config.previewMaxChars > 0) {
      try {
        const raw = await readRawPrefix(message, config.rawScanMaxBytes);
        const content = extractMailContent(raw.text, config.previewMaxChars);
        scan = { ...content, previewEnabled: true, rawTruncated: raw.truncated };
      } catch (err) {
        logEvent("warn", "raw_read_failed", "failed to read raw email", {
          reason: errorReason(err),
        });
      }
    }

    if (!config.webhookUrl) {
      logEvent("warn", "webhook_skipped", "webhook url not configured", {
        reason: "missing_webhook_url",
      });
      await fallbackOrFail(message, config, "missing_webhook_url");
      return;
    }

    const payload = buildPayload({
      from,
      to,
      receivedAt,
      subject,
      messageId,
      date,
      size,
      scan,
    });
    const body = JSON.stringify(payload);
    const delivery = deliverWebhook({
      url: config.webhookUrl,
      secret: config.webhookSecret,
      body,
      timeoutMs: config.webhookTimeoutMs,
    });
    ctx.waitUntil(delivery);
    const result = await delivery;
    if (result.ok) return;
    await fallbackOrFail(message, config, result.reason);
  },
};

// env 설정을 읽는다. 비밀값은 호출부 밖으로 로그하지 않는다.
function readConfig(env) {
  return {
    webhookUrl: String(env.WEBHOOK_URL || "").trim(),
    webhookSecret: String(env.WEBHOOK_SECRET || ""),
    allowedTo: parseAddressPatterns(env.ALLOWED_TO),
    allowedFrom: parseAddressPatterns(env.ALLOWED_FROM),
    forwardTo: String(env.FORWARD_TO || "").trim(),
    previewMaxChars: clampInt(
      env.PREVIEW_MAX_CHARS,
      0,
      MAX_PREVIEW_CHARS,
      DEFAULT_PREVIEW_MAX_CHARS,
    ),
    rawScanMaxBytes: clampInt(
      env.RAW_SCAN_MAX_BYTES,
      MIN_RAW_SCAN_BYTES,
      MAX_RAW_SCAN_BYTES,
      DEFAULT_RAW_SCAN_MAX_BYTES,
    ),
    webhookTimeoutMs: clampInt(
      env.WEBHOOK_TIMEOUT_MS,
      MIN_WEBHOOK_TIMEOUT_MS,
      MAX_WEBHOOK_TIMEOUT_MS,
      DEFAULT_WEBHOOK_TIMEOUT_MS,
    ),
  };
}

function clampInt(rawValue, min, max, fallback) {
  if (rawValue === undefined || rawValue === null || rawValue === "") return fallback;
  const parsed = Number.parseInt(String(rawValue), 10);
  if (!Number.isFinite(parsed)) return fallback;
  return Math.min(max, Math.max(min, parsed));
}

function normalizeAddress(value) {
  const text = String(value || "").trim();
  const angle = text.match(/<([^<>]+)>/);
  return (angle ? angle[1] : text).trim().toLowerCase();
}

export function parseAddressPatterns(value) {
  if (!value) return [];
  return String(value)
    .split(/[,\s]+/)
    .map((item) => item.trim().toLowerCase())
    .filter(Boolean);
}

// 허용 패턴: 정확한 주소, "*@domain" 또는 "@domain" 도메인 일치, "*" 전체 허용.
export function isAllowed(address, patterns) {
  if (!patterns || patterns.length === 0) return true;
  const addr = normalizeAddress(address);
  if (!addr) return false;
  const at = addr.lastIndexOf("@");
  const domain = at >= 0 ? addr.slice(at + 1) : "";
  return patterns.some((pattern) => {
    if (pattern === "*") return true;
    if (pattern.startsWith("*@")) return domain !== "" && domain === pattern.slice(2);
    if (pattern.startsWith("@")) return domain !== "" && domain === pattern.slice(1);
    return pattern === addr;
  });
}

function readHeader(message, name) {
  try {
    return message.headers && typeof message.headers.get === "function"
      ? message.headers.get(name) || ""
      : "";
  } catch (err) {
    logEvent("warn", "header_read_failed", "failed to read email header", {
      header: name,
      reason: errorReason(err),
    });
    return "";
  }
}

export function buildPayload({
  from,
  to,
  receivedAt,
  subject,
  messageId,
  date,
  size,
  scan,
}) {
  const payload = {
    event: "email.received",
    schemaVersion: SCHEMA_VERSION,
    receivedAt,
    from,
    to,
    subject,
    messageId,
    date,
    size,
    rawTruncated: Boolean(scan && scan.rawTruncated),
    attachments: (scan && scan.attachments) || [],
    attachmentsTruncated: Boolean(scan && scan.attachmentsTruncated),
  };
  if (scan && scan.previewEnabled) {
    payload.preview = scan.preview || "";
    payload.previewTruncated = Boolean(scan.previewTruncated);
  }
  return payload;
}

// 원문 스트림은 한 번만 읽을 수 있으므로 상한까지만 읽고 나머지는 취소한다.
async function readRawPrefix(message, maxBytes) {
  const stream = message.raw;
  if (!stream || typeof stream.getReader !== "function") {
    return { text: "", truncated: false };
  }
  const reader = stream.getReader();
  const chunks = [];
  let total = 0;
  let finished = false;
  let truncated = false;
  try {
    while (!finished && total < maxBytes) {
      const { done, value } = await reader.read();
      if (done) {
        finished = true;
        break;
      }
      if (!value || value.length === 0) continue;
      const remaining = maxBytes - total;
      if (value.length > remaining) {
        chunks.push(value.subarray(0, remaining));
        total += remaining;
        truncated = true;
        break;
      }
      chunks.push(value);
      total += value.length;
    }
  } finally {
    if (!finished) {
      truncated = true;
      try {
        await reader.cancel("raw scan limit reached");
      } catch (err) {
        logEvent("warn", "raw_cancel_failed", "failed to cancel raw stream", {
          reason: errorReason(err),
        });
      }
    } else {
      reader.releaseLock();
    }
  }
  const bytes = concatChunks(chunks, total);
  return {
    text: UTF8_DECODER.decode(bytes),
    truncated: truncated || (message.rawSize || 0) > total,
  };
}

function concatChunks(chunks, total) {
  const out = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    out.set(chunk, offset);
    offset += chunk.length;
  }
  return out;
}

export function extractMailContent(rawText, previewMaxChars) {
  const attachments = [];
  let attachmentsTruncated = false;
  if (!rawText) {
    return { preview: "", previewTruncated: false, attachments, attachmentsTruncated };
  }
  const { headers, body } = splitHeadersAndBody(rawText);
  const contentType = parseStructuredHeader(headers["content-type"] || "text/plain");
  let textSource = "";
  let isHtml = false;

  if (contentType.value.startsWith("multipart/") && contentType.params.boundary) {
    const parts = splitMultipart(body, contentType.params.boundary);
    let plainPart = null;
    let htmlPart = null;
    for (const partText of parts) {
      const part = splitHeadersAndBody(partText);
      const partType = parseStructuredHeader(part.headers["content-type"] || "text/plain");
      const disposition = parseStructuredHeader(part.headers["content-disposition"] || "");
      const filename = disposition.params.filename || partType.params.name || "";
      const isAttachment = disposition.value === "attachment" || Boolean(filename);
      if (isAttachment) {
        if (attachments.length < MAX_ATTACHMENTS) {
          attachments.push({
            filename: truncate(sanitizeFilename(filename || "attachment"), MAX_FILENAME_CHARS),
            contentType: truncate(partType.value || "application/octet-stream", MAX_CONTENT_TYPE_CHARS),
            size: byteLength(part.body.trim()),
          });
        } else {
          attachmentsTruncated = true;
        }
        continue;
      }
      if (!plainPart && partType.value === "text/plain") plainPart = part;
      else if (!htmlPart && partType.value === "text/html") htmlPart = part;
    }
    if (plainPart) {
      textSource = decodeBody(plainPart.body, plainPart.headers);
    } else if (htmlPart) {
      textSource = decodeBody(htmlPart.body, htmlPart.headers);
      isHtml = true;
    }
  } else {
    const disposition = parseStructuredHeader(headers["content-disposition"] || "");
    const filename = disposition.params.filename || contentType.params.name || "";
    if (disposition.value === "attachment" || filename) {
      attachments.push({
        filename: truncate(sanitizeFilename(filename || "attachment"), MAX_FILENAME_CHARS),
        contentType: truncate(contentType.value || "application/octet-stream", MAX_CONTENT_TYPE_CHARS),
        size: byteLength(body.trim()),
      });
      return { preview: "", previewTruncated: false, attachments, attachmentsTruncated };
    }
    textSource = decodeBody(body, headers);
    isHtml = contentType.value === "text/html";
  }

  if (isHtml) textSource = htmlToText(textSource);
  const { preview, previewTruncated } = normalizePreview(textSource, previewMaxChars);
  return { preview, previewTruncated, attachments, attachmentsTruncated };
}

function splitHeadersAndBody(text) {
  const match = /\r?\n\r?\n/.exec(text);
  if (!match) return { headers: parseHeaderBlock(text), body: "" };
  return {
    headers: parseHeaderBlock(text.slice(0, match.index)),
    body: text.slice(match.index + match[0].length),
  };
}

function parseHeaderBlock(block) {
  const headers = {};
  const lines = String(block || "").split(/\r?\n/);
  let name = "";
  let value = "";
  const commit = () => {
    if (!name) return;
    const key = name.toLowerCase();
    headers[key] = headers[key] ? `${headers[key]}, ${value}` : value;
  };
  for (const line of lines) {
    if (/^[ \t]/.test(line) && name) {
      value += ` ${line.trim()}`;
      continue;
    }
    commit();
    const colon = line.indexOf(":");
    if (colon <= 0) {
      name = "";
      value = "";
      continue;
    }
    name = line.slice(0, colon).trim();
    value = line.slice(colon + 1).trim();
  }
  commit();
  return headers;
}

function parseStructuredHeader(value) {
  const text = String(value || "");
  const segments = text.split(";");
  const main = (segments.shift() || "").trim().toLowerCase();
  const params = {};
  for (const segment of segments) {
    const eq = segment.indexOf("=");
    if (eq <= 0) continue;
    const key = segment.slice(0, eq).trim().toLowerCase();
    let paramValue = segment.slice(eq + 1).trim();
    if (paramValue.startsWith('"') && paramValue.endsWith('"') && paramValue.length >= 2) {
      paramValue = paramValue.slice(1, -1).replace(/\\(.)/g, "$1");
    }
    if (key && paramValue) params[key] = paramValue;
  }
  return { value: main, params };
}

function splitMultipart(body, boundary) {
  const delimiter = `--${boundary}`;
  const closing = `${delimiter}--`;
  const parts = [];
  let current = null;
  for (const line of body.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (trimmed === delimiter || trimmed === closing) {
      if (current) parts.push(current.join("\r\n"));
      if (trimmed === closing) {
        current = null;
        break;
      }
      current = [];
      continue;
    }
    if (current) current.push(line);
  }
  if (current) parts.push(current.join("\r\n"));
  return parts.filter((part) => part.trim() !== "");
}

function decodeBody(body, headers) {
  const encoding = String(headers["content-transfer-encoding"] || "").trim().toLowerCase();
  if (encoding === "base64") return decodeBase64(body);
  if (encoding === "quoted-printable") return decodeQuotedPrintable(body);
  return body;
}

function decodeBase64(text) {
  const cleaned = String(text || "").replace(/\s+/g, "");
  try {
    const binary = atob(cleaned);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return UTF8_DECODER.decode(bytes);
  } catch (err) {
    logEvent("warn", "base64_decode_failed", "failed to decode base64 body", {
      reason: errorReason(err),
    });
    return text;
  }
}

function decodeQuotedPrintable(text) {
  const source = String(text || "").replace(/=\r?\n/g, "");
  const bytes = [];
  for (let i = 0; i < source.length; i++) {
    const ch = source[i];
    if (ch === "=" && /^[0-9A-Fa-f]{2}$/.test(source.slice(i + 1, i + 3))) {
      bytes.push(Number.parseInt(source.slice(i + 1, i + 3), 16));
      i += 2;
      continue;
    }
    for (const byte of UTF8_ENCODER.encode(ch)) bytes.push(byte);
  }
  return UTF8_DECODER.decode(new Uint8Array(bytes));
}

function htmlToText(html) {
  return String(html || "")
    .replace(/<(script|style)[^>]*>[\s\S]*?<\/\1>/gi, " ")
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<\/(p|div|li|tr|h[1-6])>/gi, "\n")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'")
    .replace(/&amp;/gi, "&");
}

function normalizePreview(text, maxChars) {
  const collapsed = String(text || "")
    .replace(/\r\n?/g, "\n")
    .replace(/[ \t]+/g, " ")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
  if (maxChars <= 0) return { preview: "", previewTruncated: collapsed.length > 0 };
  const chars = Array.from(collapsed);
  if (chars.length <= maxChars) {
    return { preview: collapsed, previewTruncated: false };
  }
  return {
    preview: chars.slice(0, maxChars).join("").trimEnd(),
    previewTruncated: true,
  };
}

function sanitizeFilename(name) {
  const cleaned = String(name || "")
    .replace(/[\u0000-\u001f\u007f]/g, "")
    .split(/[\\/]/)
    .pop();
  return cleaned || "attachment";
}

function byteLength(text) {
  return UTF8_ENCODER.encode(String(text || "")).length;
}

function truncate(value, maxChars) {
  const chars = Array.from(String(value === undefined || value === null ? "" : value));
  if (chars.length <= maxChars) return chars.join("");
  return chars.slice(0, maxChars).join("");
}

export async function signBody(secret, body) {
  const key = await crypto.subtle.importKey(
    "raw",
    UTF8_ENCODER.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const signature = await crypto.subtle.sign("HMAC", key, UTF8_ENCODER.encode(body));
  const hex = Array.from(new Uint8Array(signature), (byte) => byte.toString(16).padStart(2, "0")).join("");
  return `sha256=${hex}`;
}

async function deliverWebhook({ url, secret, body, timeoutMs }) {
  const startedAt = Date.now();
  const headers = {
    "Content-Type": "application/json; charset=utf-8",
    "User-Agent": USER_AGENT,
    "X-Webhook-Event": "email.received",
  };
  if (secret) {
    headers["X-Signature-256"] = await signBody(secret, body);
    headers["Authorization"] = `Bearer ${secret}`;
  }
  try {
    const response = await fetch(url, {
      method: "POST",
      headers,
      body,
      signal: AbortSignal.timeout(timeoutMs),
    });
    const ms = Date.now() - startedAt;
    if (!response.ok) {
      logEvent("error", "webhook_failed", "webhook returned non-2xx", {
        status: response.status,
        ms,
        reason: "http_status",
      });
      return { ok: false, reason: "http_status", status: response.status, ms };
    }
    logEvent("info", "webhook_sent", "webhook delivered", {
      status: response.status,
      ms,
    });
    return { ok: true, status: response.status, ms };
  } catch (err) {
    const ms = Date.now() - startedAt;
    const reason =
      err && (err.name === "TimeoutError" || err.name === "AbortError")
        ? "timeout"
        : "network_error";
    logEvent("error", "webhook_failed", "webhook request failed", {
      reason,
      ms,
      error: truncate(errorReason(err), 200),
    });
    return { ok: false, reason, ms };
  }
}

// 웹훅 실패·미설정 시: FORWARD_TO가 있으면 그 주소로 넘기고,
// 없으면 설정 누락은 영구 거절, 일시 실패는 예외를 던져 4xx 재시도를 유도한다.
async function fallbackOrFail(message, config, reason) {
  if (config.forwardTo) {
    try {
      const headers = new Headers({ "X-Email-Push-Fallback": reason });
      await message.forward(config.forwardTo, headers);
      logEvent("warn", "forwarded", "email forwarded to fallback", { reason });
      return;
    } catch (err) {
      logEvent("error", "forward_failed", "fallback forward failed", {
        reason: errorReason(err),
      });
      throw err;
    }
  }
  if (reason === "missing_webhook_url") {
    logEvent("error", "email_rejected", "webhook not configured", { reason });
    message.setReject("Email webhook not configured");
    return;
  }
  logEvent("error", "email_deferred", "webhook failed without fallback", { reason });
  throw new Error(`webhook delivery failed: ${reason}`);
}

function errorReason(err) {
  return err instanceof Error ? err.message : String(err);
}

function formatLogValue(value) {
  const raw = String(value === undefined || value === null ? "" : value);
  const needsQuotes = raw === "" || /[\s"=]/.test(raw);
  const escaped = raw
    .replace(/\\/g, "\\\\")
    .replace(/\r/g, "\\r")
    .replace(/\n/g, "\\n")
    .replace(/\t/g, "\\t")
    .replace(/"/g, '\\"');
  return needsQuotes ? `"${escaped}"` : escaped;
}

export function formatLogfmt(fields) {
  return Object.entries(fields)
    .filter(([, value]) => value !== undefined && value !== null)
    .map(([key, value]) => `${key}=${formatLogValue(value)}`)
    .join(" ");
}

function logEvent(level, event, message, fields = {}) {
  const line = formatLogfmt({
    ts: new Date().toISOString(),
    level,
    msg: message,
    event,
    ...fields,
  });
  if (level === "error") console.error(line);
  else if (level === "warn") console.warn(line);
  else console.log(line);
}
