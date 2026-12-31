// email-push-webhook 단위 테스트. 의존성 없이 Node 22 내장 node:test만 쓴다.
// 실행: node --test devices/cloudflare-worker/projects/email-push-webhook/test-worker.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { createHmac } from "node:crypto";
import worker, {
  extractMailContent,
  formatLogfmt,
  isAllowed,
  parseAddressPatterns,
  signBody,
} from "./worker.js";

const HOOK_URL = "https://hooks.example.com/email";
const TEST_SECRET = "unit-test-secret";

const MULTIPART_RAW = [
  "From: sender@example.com",
  "To: owner@example.com",
  "Subject: Test subject",
  "Message-ID: <msg-1@example.com>",
  "Date: Thu, 31 Dec 2026 10:00:00 +0900",
  "MIME-Version: 1.0",
  'Content-Type: multipart/mixed; boundary="b1"',
  "",
  "--b1",
  "Content-Type: text/plain; charset=utf-8",
  "Content-Transfer-Encoding: quoted-printable",
  "",
  "Hello =ED=95=9C=EA=B8=80",
  "second line",
  "--b1",
  'Content-Type: application/pdf; name="report.pdf"',
  'Content-Disposition: attachment; filename="report.pdf"',
  "Content-Transfer-Encoding: base64",
  "",
  "JVBERi0=",
  "--b1--",
  "",
].join("\r\n");

function makeMessage(options = {}) {
  const {
    from = "sender@example.com",
    to = "owner@example.com",
    subject = "Test subject",
    messageId = "<msg-1@example.com>",
    date = "Thu, 31 Dec 2026 10:00:00 +0900",
    raw = MULTIPART_RAW,
    rawSize = null,
  } = options;
  const headers = new Headers({
    Subject: subject,
    "Message-ID": messageId,
    Date: date,
  });
  const bytes = new TextEncoder().encode(raw || "");
  const state = { rejected: null, forwarded: [] };
  const rawStream =
    raw === null
      ? null
      : new ReadableStream({
          start(controller) {
            controller.enqueue(bytes);
            controller.close();
          },
        });
  return {
    from,
    to,
    headers,
    raw: rawStream,
    rawSize: rawSize === null ? bytes.length : rawSize,
    state,
    setReject(reason) {
      state.rejected = reason;
    },
    async forward(target, extraHeaders) {
      state.forwarded.push({ target, headers: extraHeaders });
    },
  };
}

function makeCtx() {
  const pending = [];
  return {
    pending,
    waitUntil(promise) {
      pending.push(promise);
    },
  };
}

function captureConsole(t) {
  const lines = [];
  const original = { log: console.log, warn: console.warn, error: console.error };
  const record = (...args) => {
    lines.push(args.join(" "));
  };
  console.log = record;
  console.warn = record;
  console.error = record;
  t.after(() => {
    console.log = original.log;
    console.warn = original.warn;
    console.error = original.error;
  });
  return lines;
}

function stubFetch(t, handler) {
  const originalFetch = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    return handler(url, init);
  };
  t.after(() => {
    globalThis.fetch = originalFetch;
  });
  return calls;
}

test("parseAddressPatterns and isAllowed match exact, domain, and wildcard patterns", () => {
  assert.deepEqual(parseAddressPatterns(" Owner@Example.com , *@team.example "), [
    "owner@example.com",
    "*@team.example",
  ]);
  const patterns = parseAddressPatterns("owner@example.com, *@team.example, @org.example");
  assert.equal(isAllowed("owner@example.com", patterns), true);
  assert.equal(isAllowed("Owner <OWNER@example.com>", patterns), true);
  assert.equal(isAllowed("someone@team.example", patterns), true);
  assert.equal(isAllowed("someone@org.example", patterns), true);
  assert.equal(isAllowed("someone@example.com", patterns), false);
  assert.equal(isAllowed("someone@example.com", []), true);
  assert.equal(isAllowed("", patterns), false);
});

test("allowlist rejects disallowed recipient without calling the webhook", async (t) => {
  const logs = captureConsole(t);
  const fetchCalls = stubFetch(t, () => new Response(null, { status: 204 }));
  const message = makeMessage({ to: "other@example.com" });
  const ctx = makeCtx();
  await worker.email(message, { WEBHOOK_URL: HOOK_URL, ALLOWED_TO: "owner@example.com" }, ctx);
  assert.equal(message.state.rejected, "Recipient not allowed");
  assert.equal(fetchCalls.length, 0);
  assert.equal(ctx.pending.length, 0);
  assert.ok(logs.some((line) => line.includes("event=email_rejected")));
  assert.ok(logs.some((line) => line.includes("reason=recipient_not_allowed")));
});

test("allowlist rejects disallowed sender and allows matching sender", async (t) => {
  captureConsole(t);
  const fetchCalls = stubFetch(t, () => new Response(null, { status: 204 }));
  const blocked = makeMessage({ from: "bad@other.example" });
  await worker.email(
    blocked,
    { WEBHOOK_URL: HOOK_URL, ALLOWED_FROM: "*@example.org" },
    makeCtx(),
  );
  assert.equal(blocked.state.rejected, "Sender not allowed");
  assert.equal(fetchCalls.length, 0);

  const allowed = makeMessage({ from: "Sender <sender@example.org>" });
  const ctx = makeCtx();
  await worker.email(
    allowed,
    { WEBHOOK_URL: HOOK_URL, ALLOWED_FROM: "*@example.org", ALLOWED_TO: "*@example.com" },
    ctx,
  );
  assert.equal(allowed.state.rejected, null);
  assert.equal(fetchCalls.length, 1);
  assert.equal(ctx.pending.length, 1);
});

test("webhook payload shape, HMAC signature header, and waitUntil are correct", async (t) => {
  const logs = captureConsole(t);
  const fetchCalls = stubFetch(t, () => new Response(null, { status: 204 }));
  const message = makeMessage();
  const ctx = makeCtx();
  await worker.email(
    message,
    { WEBHOOK_URL: HOOK_URL, WEBHOOK_SECRET: TEST_SECRET },
    ctx,
  );

  assert.equal(fetchCalls.length, 1);
  const { url, init } = fetchCalls[0];
  assert.equal(url, HOOK_URL);
  assert.equal(init.method, "POST");
  assert.equal(init.headers["Content-Type"], "application/json; charset=utf-8");
  assert.equal(init.headers["Authorization"], `Bearer ${TEST_SECRET}`);
  assert.equal(init.headers["X-Webhook-Event"], "email.received");

  const expectedSignature = `sha256=${createHmac("sha256", TEST_SECRET)
    .update(init.body)
    .digest("hex")}`;
  assert.equal(init.headers["X-Signature-256"], expectedSignature);
  assert.equal(await signBody(TEST_SECRET, init.body), expectedSignature);
  assert.ok(init.signal instanceof AbortSignal);

  const payload = JSON.parse(init.body);
  assert.equal(payload.event, "email.received");
  assert.equal(payload.schemaVersion, 1);
  assert.ok(!Number.isNaN(Date.parse(payload.receivedAt)));
  assert.equal(payload.from, "sender@example.com");
  assert.equal(payload.to, "owner@example.com");
  assert.equal(payload.subject, "Test subject");
  assert.equal(payload.messageId, "<msg-1@example.com>");
  assert.equal(payload.date, "Thu, 31 Dec 2026 10:00:00 +0900");
  assert.equal(payload.size, new TextEncoder().encode(MULTIPART_RAW).length);
  assert.equal(payload.rawTruncated, false);
  assert.deepEqual(payload.attachments, [
    { filename: "report.pdf", contentType: "application/pdf", size: 8 },
  ]);
  assert.equal(payload.attachmentsTruncated, false);
  assert.equal(payload.preview, "Hello 한글\nsecond line");
  assert.equal(payload.previewTruncated, false);

  assert.equal(ctx.pending.length, 1);
  await Promise.all(ctx.pending);
  assert.ok(logs.length > 0);
  assert.ok(logs.some((line) => line.includes("event=webhook_sent")));
  assert.ok(logs.some((line) => line.includes("status=204")));
  for (const line of logs) {
    assert.equal(line.includes(TEST_SECRET), false, "secret must not be logged");
    assert.equal(line.includes("second line"), false, "preview must not be logged");
  }
});

test("HMAC signature differs when the secret or body changes", async () => {
  const first = await signBody(TEST_SECRET, '{"a":1}');
  const same = await signBody(TEST_SECRET, '{"a":1}');
  const otherBody = await signBody(TEST_SECRET, '{"a":2}');
  const otherSecret = await signBody("other-unit-secret", '{"a":1}');
  assert.equal(first, same);
  assert.notEqual(first, otherBody);
  assert.notEqual(first, otherSecret);
  assert.match(first, /^sha256=[0-9a-f]{64}$/);
});

test("timeout aborts the request, logs webhook_failed, and throws without fallback", async (t) => {
  const logs = captureConsole(t);
  stubFetch(t, (url, init) => {
    return new Promise((resolve, reject) => {
      // AbortSignal.timeout의 타이머는 unref되므로, 테스트가 끝나지 않게 ref 타이머를 둔다.
      const keepAlive = setTimeout(() => {}, 5000);
      init.signal.addEventListener("abort", () => {
        clearTimeout(keepAlive);
        const err = new Error("aborted by timeout");
        err.name = "TimeoutError";
        reject(err);
      });
    });
  });
  const startedAt = Date.now();
  await assert.rejects(
    () =>
      worker.email(
        makeMessage(),
        {
          WEBHOOK_URL: HOOK_URL,
          WEBHOOK_SECRET: TEST_SECRET,
          WEBHOOK_TIMEOUT_MS: "100",
        },
        makeCtx(),
      ),
    /webhook delivery failed: timeout/,
  );
  assert.ok(Date.now() - startedAt >= 80);
  assert.ok(logs.some((line) => line.includes("event=webhook_failed")));
  assert.ok(logs.some((line) => line.includes("reason=timeout")));
  assert.ok(logs.some((line) => line.includes("event=email_deferred")));
  for (const line of logs) assert.equal(line.includes(TEST_SECRET), false);
});

test("non-2xx response falls back to FORWARD_TO with a marker header", async (t) => {
  const logs = captureConsole(t);
  stubFetch(t, () => new Response("down", { status: 503 }));
  const message = makeMessage();
  await worker.email(
    message,
    { WEBHOOK_URL: HOOK_URL, FORWARD_TO: "fallback@example.com" },
    makeCtx(),
  );
  assert.equal(message.state.rejected, null);
  assert.equal(message.state.forwarded.length, 1);
  assert.equal(message.state.forwarded[0].target, "fallback@example.com");
  assert.equal(
    message.state.forwarded[0].headers.get("x-email-push-fallback"),
    "http_status",
  );
  assert.ok(logs.some((line) => line.includes("event=webhook_failed")));
  assert.ok(logs.some((line) => line.includes("status=503")));
  assert.ok(logs.some((line) => line.includes("event=forwarded")));
});

test("network error without FORWARD_TO rejects for sender retry, not setReject", async (t) => {
  const logs = captureConsole(t);
  stubFetch(t, () => {
    throw new TypeError("fetch failed");
  });
  const message = makeMessage();
  await assert.rejects(
    () => worker.email(message, { WEBHOOK_URL: HOOK_URL }, makeCtx()),
    /webhook delivery failed: network_error/,
  );
  assert.equal(message.state.rejected, null);
  assert.equal(message.state.forwarded.length, 0);
  assert.ok(logs.some((line) => line.includes("event=webhook_failed")));
  assert.ok(logs.some((line) => line.includes("reason=network_error")));
});

test("missing WEBHOOK_URL forwards when FORWARD_TO is set, otherwise rejects", async (t) => {
  const logs = captureConsole(t);
  stubFetch(t, () => {
    throw new Error("fetch must not be called without WEBHOOK_URL");
  });

  const forwarded = makeMessage();
  await worker.email(forwarded, { FORWARD_TO: "fallback@example.com" }, makeCtx());
  assert.equal(forwarded.state.forwarded.length, 1);
  assert.equal(
    forwarded.state.forwarded[0].headers.get("x-email-push-fallback"),
    "missing_webhook_url",
  );
  assert.ok(logs.some((line) => line.includes("event=webhook_skipped")));

  const rejected = makeMessage();
  await worker.email(rejected, {}, makeCtx());
  assert.equal(rejected.state.rejected, "Email webhook not configured");
  assert.equal(rejected.state.forwarded.length, 0);
  assert.ok(logs.some((line) => line.includes("event=email_rejected")));
});

test("preview is truncated to PREVIEW_MAX_CHARS and metadata caps are enforced", async (t) => {
  captureConsole(t);
  const fetchCalls = stubFetch(t, () => new Response(null, { status: 204 }));
  const longSubject = "S".repeat(2000);
  const longFilename = `${"f".repeat(400)}.pdf`;
  const raw = [
    "Subject: " + longSubject,
    "Message-ID: <" + "m".repeat(900) + "@example.com>",
    'Content-Type: multipart/mixed; boundary="b1"',
    "",
    "--b1",
    "Content-Type: text/plain",
    "",
    "a".repeat(200),
    "--b1",
    "Content-Type: application/pdf",
    `Content-Disposition: attachment; filename="${longFilename}"`,
    "",
    "JVBERi0=",
    "--b1--",
    "",
  ].join("\r\n");
  const message = makeMessage({ raw, subject: longSubject, messageId: "<x@example.com>" });
  await worker.email(
    message,
    { WEBHOOK_URL: HOOK_URL, PREVIEW_MAX_CHARS: "20" },
    makeCtx(),
  );
  const payload = JSON.parse(fetchCalls[0].init.body);
  assert.equal(payload.preview.length, 20);
  assert.equal(payload.preview, "a".repeat(20));
  assert.equal(payload.previewTruncated, true);
  assert.equal(payload.subject.length, 1000);
  assert.equal(payload.attachments.length, 1);
  assert.equal(payload.attachments[0].filename.length, 255);
});

test("PREVIEW_MAX_CHARS=0 skips raw reading and omits preview and attachments", async (t) => {
  captureConsole(t);
  const fetchCalls = stubFetch(t, () => new Response(null, { status: 204 }));
  const message = makeMessage();
  await worker.email(
    message,
    { WEBHOOK_URL: HOOK_URL, PREVIEW_MAX_CHARS: "0" },
    makeCtx(),
  );
  const payload = JSON.parse(fetchCalls[0].init.body);
  assert.equal("preview" in payload, false);
  assert.equal("previewTruncated" in payload, false);
  assert.deepEqual(payload.attachments, []);
  assert.equal(message.raw.locked, false);
});

test("RAW_SCAN_MAX_BYTES caps the read and marks rawTruncated", async (t) => {
  captureConsole(t);
  const fetchCalls = stubFetch(t, () => new Response(null, { status: 204 }));
  const raw = `Subject: Big\r\n\r\n${"x".repeat(5000)}`;
  const message = makeMessage({ raw, subject: "Big" });
  await worker.email(
    message,
    { WEBHOOK_URL: HOOK_URL, RAW_SCAN_MAX_BYTES: "1024", PREVIEW_MAX_CHARS: "500" },
    makeCtx(),
  );
  const payload = JSON.parse(fetchCalls[0].init.body);
  assert.equal(payload.rawTruncated, true);
  assert.equal(payload.size, new TextEncoder().encode(raw).length);
  assert.ok(payload.preview.length <= 500);
});

test("extractMailContent decodes base64 text and strips html-only bodies", () => {
  const base64Body = Buffer.from("안녕하세요 메일", "utf8").toString("base64");
  const base64Raw = [
    "Content-Type: multipart/alternative; boundary=alt",
    "",
    "--alt",
    "Content-Type: text/plain; charset=utf-8",
    "Content-Transfer-Encoding: base64",
    "",
    base64Body,
    "--alt--",
  ].join("\r\n");
  const fromBase64 = extractMailContent(base64Raw, 100);
  assert.equal(fromBase64.preview, "안녕하세요 메일");
  assert.equal(fromBase64.previewTruncated, false);

  const htmlRaw = [
    "Content-Type: text/html; charset=utf-8",
    "",
    "<style>p{color:red}</style><p>Hello <b>world</b></p><script>alert(1)</script>",
  ].join("\r\n");
  const fromHtml = extractMailContent(htmlRaw, 100);
  assert.equal(fromHtml.preview, "Hello world");
});

test("attachments beyond MAX_ATTACHMENTS are counted as truncated", () => {
  const parts = [];
  for (let i = 0; i < 25; i++) {
    parts.push(
      "--b",
      "Content-Type: application/octet-stream",
      `Content-Disposition: attachment; filename="file-${i}.bin"`,
      "",
      "ZGF0YQ==",
    );
  }
  parts.push("--b--", "");
  const raw = [
    'Content-Type: multipart/mixed; boundary="b"',
    "",
    ...parts,
  ].join("\r\n");
  const content = extractMailContent(raw, 100);
  assert.equal(content.attachments.length, 20);
  assert.equal(content.attachmentsTruncated, true);
});

test("formatLogfmt escapes newlines, quotes, and equals signs on one line", () => {
  const line = formatLogfmt({
    ts: "2026-12-31T10:00:00.000Z",
    level: "info",
    msg: "line\nbreak",
    event: "email_received",
    note: 'a=b "quoted"',
  });
  assert.equal(line.includes("\n"), false);
  assert.ok(line.includes('msg="line\\nbreak"'));
  assert.ok(line.includes('note="a=b \\"quoted\\""'));
  assert.ok(line.includes("event=email_received"));
});
