// GitHub push webhook → local update forwarder Worker (Plan B skeleton).
// 수신: POST /webhook (헤더 X-Hub-Signature-256: sha256=<hex>, X-GitHub-Event, X-GitHub-Delivery)
// ping 이벤트는 200으로 답하고, push는 ALLOWED_REFS·ALLOWED_REPO 필터를 통과한 것만
// LOCAL_UPDATE_URL로 서명된 JSON을 전달한다.
// Telemetry: none. Ads: none.

const encoder = new TextEncoder();
const DEFAULT_FORWARD_TIMEOUT_MS = 5000;
const DEFAULT_ALLOWED_REFS = 'refs/heads/main';
const MAX_COMMIT_MESSAGE_LENGTH = 200;

// 로그는 grep 하기 쉽게 event= 키를 앞에 둔 한 줄 logfmt로 남긴다. 비밀값은 남기지 않는다.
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
async function sha256Bytes(text) {
  return new Uint8Array(await crypto.subtle.digest('SHA-256', encoder.encode(text)));
}

async function constantTimeEqual(left, right) {
  if (typeof left !== 'string' || typeof right !== 'string' || !left || !right) return false;
  const [a, b] = await Promise.all([sha256Bytes(left), sha256Bytes(right)]);
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) diff |= a[i] ^ b[i];
  return diff === 0;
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

// GitHub의 X-Hub-Signature-256 헤더(`sha256=<64 hex>`)를 원문 본문의 HMAC-SHA256과 상수 시간 비교로 검증한다.
async function verifySignature(secret, bodyText, headerValue) {
  if (typeof headerValue !== 'string') return false;
  const match = /^sha256=([0-9a-fA-F]{64})$/.exec(headerValue.trim());
  if (!match) return false;
  const expected = await hmacSha256Hex(secret, bodyText);
  return constantTimeEqual(match[1].toLowerCase(), expected);
}

function parseAllowedRefs(env) {
  const raw = (env.ALLOWED_REFS ?? '').trim() || DEFAULT_ALLOWED_REFS;
  const refs = raw.split(',').map((item) => item.trim()).filter(Boolean);
  return refs.length > 0 ? refs : [DEFAULT_ALLOWED_REFS];
}

function firstLine(text) {
  if (typeof text !== 'string') return '';
  return text.split(/\r?\n/, 1)[0].trim().slice(0, MAX_COMMIT_MESSAGE_LENGTH);
}

function repoFullName(payload) {
  if (typeof payload?.repository?.full_name === 'string') return payload.repository.full_name;
  if (typeof payload?.repo === 'string') return payload.repo;
  return '';
}

async function forwardEvent(env, eventPayload) {
  const body = JSON.stringify(eventPayload);
  const started = Date.now();
  const signature = await hmacSha256Hex(env.LOCAL_UPDATE_TOKEN, body);
  try {
    const response = await fetch(env.LOCAL_UPDATE_URL, {
      method: 'POST',
      headers: {
        'content-type': 'application/json; charset=utf-8',
        authorization: `Bearer ${env.LOCAL_UPDATE_TOKEN}`,
        'x-signature-256': `sha256=${signature}`,
        'user-agent': 'github-push-webhook',
      },
      body,
      signal: AbortSignal.timeout(positiveInt(env.FORWARD_TIMEOUT_MS, DEFAULT_FORWARD_TIMEOUT_MS)),
    });
    logEvent(
      'webhook_forwarded',
      { status: response.status, ms: Date.now() - started, repo: eventPayload.repo, deliveryId: eventPayload.deliveryId },
      response.ok ? 'info' : 'warn',
    );
  } catch (error) {
    logEvent(
      'webhook_forward_failed',
      {
        reason: error?.name ?? 'Error',
        message: error?.message ?? String(error),
        ms: Date.now() - started,
        repo: eventPayload.repo,
        deliveryId: eventPayload.deliveryId,
      },
      'error',
    );
  }
}

async function handleWebhook(request, env, ctx) {
  const secret = env.GITHUB_WEBHOOK_SECRET;
  if (!secret) {
    logEvent('webhook_rejected', { reason: 'secret_not_configured' }, 'error');
    return jsonResponse({ ok: false, error: 'secret_not_configured' }, 500);
  }

  const bodyText = await request.text();
  const signatureHeader = request.headers.get('x-hub-signature-256');
  if (!(await verifySignature(secret, bodyText, signatureHeader))) {
    logEvent('webhook_rejected', { reason: signatureHeader ? 'bad_signature' : 'missing_signature' }, 'warn');
    return jsonResponse({ ok: false, error: 'unauthorized' }, 401);
  }

  let payload;
  try {
    payload = JSON.parse(bodyText);
  } catch {
    logEvent('webhook_rejected', { reason: 'invalid_json' }, 'warn');
    return jsonResponse({ ok: false, error: 'invalid_json' }, 400);
  }

  const event = (request.headers.get('x-github-event') || '').trim().toLowerCase();
  const deliveryId = request.headers.get('x-github-delivery') || null;

  if (event === 'ping') {
    logEvent('webhook_ping', { deliveryId });
    return jsonResponse({ ok: true, event: 'ping' }, 200);
  }
  if (event !== 'push') {
    logEvent('webhook_ignored', { reason: 'event_not_supported', event: event || 'none', deliveryId });
    return jsonResponse({ ok: true, ignored: 'event_not_supported' }, 200);
  }

  const repo = repoFullName(payload);
  const ref = typeof payload?.ref === 'string' ? payload.ref : '';
  if (!ref) {
    logEvent('webhook_rejected', { reason: 'missing_ref', deliveryId }, 'warn');
    return jsonResponse({ ok: false, error: 'missing_ref' }, 400);
  }

  if (!parseAllowedRefs(env).includes(ref)) {
    // 다른 브랜치는 전달하지 않고 200으로 끝내 GitHub 재시도를 막는다.
    logEvent('webhook_ignored', { reason: 'ref_not_allowed', repo, ref, deliveryId });
    return jsonResponse({ ok: true, ignored: 'ref_not_allowed' }, 200);
  }

  const allowedRepo = (env.ALLOWED_REPO || '').trim().toLowerCase();
  if (allowedRepo && repo.toLowerCase() !== allowedRepo) {
    logEvent('webhook_ignored', { reason: 'repo_not_allowed', repo, ref, deliveryId });
    return jsonResponse({ ok: true, ignored: 'repo_not_allowed' }, 200);
  }

  if (!env.LOCAL_UPDATE_URL || !env.LOCAL_UPDATE_TOKEN) {
    logEvent('webhook_rejected', { reason: 'forward_not_configured' }, 'error');
    return jsonResponse({ ok: false, error: 'forward_not_configured' }, 500);
  }

  const eventPayload = {
    source: 'github-push',
    repo,
    ref,
    before: typeof payload?.before === 'string' ? payload.before : '',
    after: typeof payload?.after === 'string' ? payload.after : '',
    deliveryId,
    headCommitMessage: firstLine(payload?.head_commit?.message),
    receivedAt: new Date().toISOString(),
  };
  ctx.waitUntil(forwardEvent(env, eventPayload));
  logEvent('webhook_accepted', { repo, ref, deliveryId });
  return jsonResponse({ ok: true, event: 'push' }, 200);
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname !== '/webhook') {
      return jsonResponse({ ok: false, error: 'not_found' }, 404);
    }
    if (request.method !== 'POST') {
      return jsonResponse({ ok: false, error: 'method_not_allowed' }, 405, { allow: 'POST' });
    }
    return handleWebhook(request, env, ctx);
  },
};
