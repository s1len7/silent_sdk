// Gmail watch Pub/Sub push webhook Worker (Plan B skeleton).
// 수신: POST /pubsub?token=<PUBSUB_PUSH_TOKEN> (또는 X-PubSub-Token 헤더)
// Pub/Sub 봉투(message.data base64url)를 풀어 WEBHOOK_URL로 서명된 JSON을 전달한다.
// Gmail users.watch()는 7일 뒤 만료되므로 주간 크론(scheduled)에서 GMAIL_WATCH_RENEW_URL을 호출한다.
// Telemetry: none. Ads: none.

const encoder = new TextEncoder();
const DEFAULT_FORWARD_TIMEOUT_MS = 5000;
const DEFAULT_RENEW_TIMEOUT_MS = 10000;

// 로그는 grep 하기 쉽게 event= 키를 앞에 둔 한 줄 logfmt로 남긴다.
function logEvent(event, fields = {}, level = 'info') {
  const parts = [`event=${event}`];
  for (const [key, value] of Object.entries(fields)) {
    if (value === undefined || value === null) continue;
    const text = String(value);
    parts.push(/^[A-Za-z0-9_./:@-]+$/.test(text) ? `${key}=${text}` : `${key}=${JSON.stringify(text)}`);
  }
  const line = parts.join(' ');
  if (level === 'error') console.error(line);
  else if (level === 'warn') console.warn(line);
  else console.log(line);
}

function jsonResponse(body, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8', ...extraHeaders },
  });
}

function positiveInt(value, fallback) {
  const parsed = Number.parseInt(value ?? '', 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : fallback;
}

// 비밀값 비교는 두 값의 SHA-256 해시를 바이트 단위 XOR로 비교해 길이·내용에 따른 시간 차이를 없앤다.
async function constantTimeEqual(left, right) {
  if (typeof left !== 'string' || typeof right !== 'string' || !left || !right) return false;
  const [leftHash, rightHash] = await Promise.all([
    crypto.subtle.digest('SHA-256', encoder.encode(left)),
    crypto.subtle.digest('SHA-256', encoder.encode(right)),
  ]);
  const a = new Uint8Array(leftHash);
  const b = new Uint8Array(rightHash);
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) diff |= a[i] ^ b[i];
  return diff === 0;
}

function decodeBase64Url(data) {
  const base64 = data.replace(/-/g, '+').replace(/_/g, '/');
  const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4);
  const binary = atob(padded);
  const bytes = Uint8Array.from(binary, (ch) => ch.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

async function hmacSha256Hex(secret, message) {
  const key = await crypto.subtle.importKey(
    'raw',
    encoder.encode(secret),
    { name: 'HMAC', hash: 'SHA-256' },
    false,
    ['sign'],
  );
  const signature = await crypto.subtle.sign('HMAC', key, encoder.encode(message));
  return [...new Uint8Array(signature)].map((byte) => byte.toString(16).padStart(2, '0')).join('');
}

function extractToken(request, url) {
  return request.headers.get('x-pubsub-token') || url.searchParams.get('token') || '';
}

// Pub/Sub 봉투에서 Gmail 알림 본문({emailAddress, historyId})을 꺼낸다. 형식이 틀리면 Error를 던진다.
function parseNotification(bodyText) {
  let envelope;
  try {
    envelope = JSON.parse(bodyText);
  } catch {
    throw new Error('invalid_json');
  }
  const data = envelope?.message?.data;
  if (typeof data !== 'string' || !data) throw new Error('missing_message_data');
  let payload;
  try {
    payload = JSON.parse(decodeBase64Url(data));
  } catch {
    throw new Error('invalid_message_data');
  }
  if (typeof payload?.emailAddress !== 'string' || !payload.emailAddress) throw new Error('missing_email_address');
  if (payload?.historyId === undefined || payload?.historyId === null || payload?.historyId === '') {
    throw new Error('missing_history_id');
  }
  return {
    emailAddress: payload.emailAddress,
    historyId: String(payload.historyId),
    messageId: typeof envelope.message.messageId === 'string' ? envelope.message.messageId : null,
    publishTime: typeof envelope.message.publishTime === 'string' ? envelope.message.publishTime : null,
  };
}

async function forwardEvent(env, eventPayload) {
  const body = JSON.stringify(eventPayload);
  const started = Date.now();
  const signature = await hmacSha256Hex(env.WEBHOOK_SECRET, body);
  try {
    const response = await fetch(env.WEBHOOK_URL, {
      method: 'POST',
      headers: {
        'content-type': 'application/json; charset=utf-8',
        authorization: `Bearer ${env.WEBHOOK_SECRET}`,
        'x-signature-256': `sha256=${signature}`,
        'user-agent': 'gmail-watch-webhook',
      },
      body,
      signal: AbortSignal.timeout(positiveInt(env.FORWARD_TIMEOUT_MS, DEFAULT_FORWARD_TIMEOUT_MS)),
    });
    logEvent(
      'webhook_forwarded',
      { status: response.status, ms: Date.now() - started, historyId: eventPayload.historyId },
      response.ok ? 'info' : 'warn',
    );
  } catch (error) {
    logEvent(
      'webhook_forward_failed',
      {
        reason: error?.name ?? 'Error',
        message: error?.message ?? String(error),
        ms: Date.now() - started,
        historyId: eventPayload.historyId,
      },
      'error',
    );
  }
}

async function handlePubSub(request, env, ctx, url) {
  const expectedToken = env.PUBSUB_PUSH_TOKEN;
  if (!expectedToken) {
    logEvent('pubsub_rejected', { reason: 'token_not_configured' }, 'error');
    return jsonResponse({ ok: false, error: 'token_not_configured' }, 500);
  }
  const providedToken = extractToken(request, url);
  if (!(await constantTimeEqual(providedToken, expectedToken))) {
    logEvent('pubsub_rejected', { reason: 'bad_token' }, 'warn');
    return jsonResponse({ ok: false, error: 'unauthorized' }, 401);
  }

  let notification;
  try {
    notification = parseNotification(await request.text());
  } catch (error) {
    logEvent('pubsub_rejected', { reason: error.message }, 'warn');
    return jsonResponse({ ok: false, error: error.message }, 400);
  }

  const allowedEmail = (env.ALLOWED_EMAIL || '').trim().toLowerCase();
  if (allowedEmail && notification.emailAddress.toLowerCase() !== allowedEmail) {
    // 다른 주소의 알림은 전달하지 않고 200으로 끝내 Pub/Sub 재시도를 막는다.
    logEvent('pubsub_ignored', { reason: 'email_not_allowed' });
    return jsonResponse({ ok: true, ignored: 'email_not_allowed' }, 200);
  }

  if (!env.WEBHOOK_URL || !env.WEBHOOK_SECRET) {
    logEvent('pubsub_rejected', { reason: 'webhook_not_configured' }, 'error');
    return jsonResponse({ ok: false, error: 'webhook_not_configured' }, 500);
  }

  const eventPayload = {
    source: 'gmail-watch',
    emailAddress: notification.emailAddress,
    historyId: notification.historyId,
    messageId: notification.messageId,
    publishTime: notification.publishTime,
    receivedAt: new Date().toISOString(),
  };
  ctx.waitUntil(forwardEvent(env, eventPayload));
  logEvent('pubsub_accepted', { email: notification.emailAddress, historyId: notification.historyId });
  return jsonResponse({ ok: true }, 200);
}

async function runWatchRenewal(env, cron) {
  const renewUrl = env.GMAIL_WATCH_RENEW_URL;
  if (!renewUrl) {
    logEvent('watch_renew_skipped', { reason: 'renew_url_unset', cron });
    return;
  }
  const started = Date.now();
  const headers = { 'content-type': 'application/json' };
  if (env.GMAIL_WATCH_RENEW_TOKEN) headers.authorization = `Bearer ${env.GMAIL_WATCH_RENEW_TOKEN}`;
  try {
    const response = await fetch(renewUrl, {
      method: 'POST',
      headers,
      body: JSON.stringify({ cron }),
      signal: AbortSignal.timeout(positiveInt(env.RENEW_TIMEOUT_MS, DEFAULT_RENEW_TIMEOUT_MS)),
    });
    logEvent(
      'watch_renew_called',
      { status: response.status, ms: Date.now() - started },
      response.ok ? 'info' : 'warn',
    );
  } catch (error) {
    logEvent(
      'watch_renew_failed',
      {
        reason: error?.name ?? 'Error',
        message: error?.message ?? String(error),
        ms: Date.now() - started,
      },
      'error',
    );
  }
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname !== '/pubsub') {
      return jsonResponse({ ok: false, error: 'not_found' }, 404);
    }
    if (request.method !== 'POST') {
      return jsonResponse({ ok: false, error: 'method_not_allowed' }, 405, { allow: 'POST' });
    }
    return handlePubSub(request, env, ctx, url);
  },

  async scheduled(event, env, ctx) {
    // Gmail users.watch()는 7일 뒤 만료된다. wrangler.toml.example의 주간 크론으로 이 갱신 훅을 돌린다.
    const task = runWatchRenewal(env, event?.cron ?? 'manual');
    if (ctx?.waitUntil) ctx.waitUntil(task);
    else await task;
  },
};
