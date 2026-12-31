// gmail-watch-webhook Worker 단위 테스트. 외부 패키지 없이 `node --test test-worker.mjs`로 실행한다.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createHmac } from 'node:crypto';

import worker from './worker.js';

const PUSH_TOKEN = 'unit-token';
const WEBHOOK_SECRET = 'unit-hmac-key';
const WEBHOOK_URL = 'https://hooks.example.com/gmail';
const ALLOWED_EMAIL = 'owner@example.com';

function makeEnv(overrides = {}) {
  return {
    PUBSUB_PUSH_TOKEN: PUSH_TOKEN,
    WEBHOOK_URL,
    WEBHOOK_SECRET,
    ...overrides,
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

function makeEnvelope(payload) {
  return JSON.stringify({
    message: {
      data: Buffer.from(JSON.stringify(payload)).toString('base64url'),
      messageId: 'msg-1',
      publishTime: '2026-12-31T00:00:00Z',
    },
    subscription: 'projects/my-gcp-project/subscriptions/gmail-push-sub',
  });
}

function pushRequest(payload, options = {}) {
  const { token = PUSH_TOKEN, headerToken, method = 'POST', rawBody, path = '/pubsub' } = options;
  const url = token === null
    ? `https://worker.example.com${path}`
    : `https://worker.example.com${path}?token=${encodeURIComponent(token)}`;
  const headers = { 'content-type': 'application/json' };
  if (headerToken !== undefined) headers['x-pubsub-token'] = headerToken;
  const body = method === 'GET' ? undefined : (rawBody ?? makeEnvelope(payload));
  return new Request(url, { method, headers, body });
}

function mockFetch(handler) {
  const original = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init });
    if (handler) return handler(url, init);
    return new Response('ok', { status: 200 });
  };
  return {
    calls,
    restore() {
      globalThis.fetch = original;
    },
  };
}

function captureConsole() {
  const original = { log: console.log, warn: console.warn, error: console.error };
  const lines = [];
  for (const level of ['log', 'warn', 'error']) {
    console[level] = (...args) => lines.push(args.join(' '));
  }
  return {
    lines,
    restore() {
      console.log = original.log;
      console.warn = original.warn;
      console.error = original.error;
    },
  };
}

test('valid Pub/Sub envelope is decoded and forwarded with HMAC signature', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const response = await worker.fetch(
      pushRequest({ emailAddress: ALLOWED_EMAIL, historyId: 987654321 }),
      makeEnv({ ALLOWED_EMAIL }),
      ctx,
    );

    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), { ok: true });
    await Promise.all(ctx.pending);

    assert.equal(fetchMock.calls.length, 1);
    const { url, init } = fetchMock.calls[0];
    assert.equal(url, WEBHOOK_URL);
    assert.equal(init.method, 'POST');
    assert.equal(init.headers.authorization, `Bearer ${WEBHOOK_SECRET}`);

    const forwarded = JSON.parse(init.body);
    assert.equal(forwarded.source, 'gmail-watch');
    assert.equal(forwarded.emailAddress, ALLOWED_EMAIL);
    assert.equal(forwarded.historyId, '987654321');
    assert.equal(forwarded.messageId, 'msg-1');
    assert.equal(forwarded.publishTime, '2026-12-31T00:00:00Z');
    assert.ok(Number.isFinite(Date.parse(forwarded.receivedAt)));

    const expectedSignature = createHmac('sha256', WEBHOOK_SECRET).update(init.body).digest('hex');
    assert.equal(init.headers['x-signature-256'], `sha256=${expectedSignature}`);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('bad token in query string is rejected with 401 and nothing is forwarded', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const response = await worker.fetch(
      pushRequest({ emailAddress: ALLOWED_EMAIL, historyId: 1 }, { token: 'wrong-token' }),
      makeEnv(),
      ctx,
    );

    assert.equal(response.status, 401);
    assert.deepEqual(await response.json(), { ok: false, error: 'unauthorized' });
    await Promise.all(ctx.pending);
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('missing token is rejected with 401', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const response = await worker.fetch(
      pushRequest({ emailAddress: ALLOWED_EMAIL, historyId: 1 }, { token: null }),
      makeEnv(),
      makeCtx(),
    );

    assert.equal(response.status, 401);
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('token in X-PubSub-Token header is accepted', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const response = await worker.fetch(
      pushRequest({ emailAddress: ALLOWED_EMAIL, historyId: 42 }, { token: null, headerToken: PUSH_TOKEN }),
      makeEnv(),
      ctx,
    );

    assert.equal(response.status, 200);
    await Promise.all(ctx.pending);
    assert.equal(fetchMock.calls.length, 1);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('ALLOWED_EMAIL filter ignores other mailboxes without forwarding', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const response = await worker.fetch(
      pushRequest({ emailAddress: 'someone@example.com', historyId: 7 }),
      makeEnv({ ALLOWED_EMAIL }),
      ctx,
    );

    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), { ok: true, ignored: 'email_not_allowed' });
    await Promise.all(ctx.pending);
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('ALLOWED_EMAIL filter compares case-insensitively', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const response = await worker.fetch(
      pushRequest({ emailAddress: 'OWNER@Example.com', historyId: 8 }),
      makeEnv({ ALLOWED_EMAIL }),
      ctx,
    );

    assert.equal(response.status, 200);
    await Promise.all(ctx.pending);
    assert.equal(fetchMock.calls.length, 1);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('malformed request JSON returns 400', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const response = await worker.fetch(
      pushRequest(undefined, { rawBody: '{not-json' }),
      makeEnv(),
      makeCtx(),
    );

    assert.equal(response.status, 400);
    assert.deepEqual(await response.json(), { ok: false, error: 'invalid_json' });
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('missing or undecodable message.data returns 400', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const noData = await worker.fetch(
      pushRequest(undefined, { rawBody: JSON.stringify({ message: {} }) }),
      makeEnv(),
      makeCtx(),
    );
    assert.equal(noData.status, 400);
    assert.deepEqual(await noData.json(), { ok: false, error: 'missing_message_data' });

    const badData = await worker.fetch(
      pushRequest(undefined, { rawBody: JSON.stringify({ message: { data: 'bm90LWpzb24' } }) }),
      makeEnv(),
      makeCtx(),
    );
    assert.equal(badData.status, 400);
    assert.deepEqual(await badData.json(), { ok: false, error: 'invalid_message_data' });

    const missingHistory = await worker.fetch(
      pushRequest({ emailAddress: ALLOWED_EMAIL }),
      makeEnv(),
      makeCtx(),
    );
    assert.equal(missingHistory.status, 400);
    assert.deepEqual(await missingHistory.json(), { ok: false, error: 'missing_history_id' });
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('non-POST /pubsub returns 405 and unknown paths return 404', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const notAllowed = await worker.fetch(pushRequest(undefined, { method: 'GET' }), makeEnv(), makeCtx());
    assert.equal(notAllowed.status, 405);
    assert.equal(notAllowed.headers.get('allow'), 'POST');

    const notFound = await worker.fetch(
      pushRequest({ emailAddress: ALLOWED_EMAIL, historyId: 1 }, { path: '/other' }),
      makeEnv(),
      makeCtx(),
    );
    assert.equal(notFound.status, 404);
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('missing webhook configuration returns 500', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const response = await worker.fetch(
      pushRequest({ emailAddress: ALLOWED_EMAIL, historyId: 1 }),
      makeEnv({ WEBHOOK_URL: '' }),
      makeCtx(),
    );

    assert.equal(response.status, 500);
    assert.deepEqual(await response.json(), { ok: false, error: 'webhook_not_configured' });
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('forwarding failure is logged and does not leave a silent catch', async () => {
  const fetchMock = mockFetch(() => {
    throw new Error('network down');
  });
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const response = await worker.fetch(
      pushRequest({ emailAddress: ALLOWED_EMAIL, historyId: 5 }),
      makeEnv(),
      ctx,
    );

    assert.equal(response.status, 200);
    await Promise.all(ctx.pending);
    assert.equal(fetchMock.calls.length, 1);
    assert.ok(consoleMock.lines.some((line) => line.includes('event=webhook_forward_failed')));
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('scheduled renewal logs and skips when GMAIL_WATCH_RENEW_URL is unset', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    await worker.scheduled({ cron: '0 3 * * 1' }, makeEnv(), ctx);
    await Promise.all(ctx.pending);

    assert.equal(fetchMock.calls.length, 0);
    assert.ok(consoleMock.lines.some((line) => line.includes('event=watch_renew_skipped')));
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('scheduled renewal calls GMAIL_WATCH_RENEW_URL with bearer token when configured', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const env = makeEnv({
      GMAIL_WATCH_RENEW_URL: 'https://renew.example.com/watch',
      GMAIL_WATCH_RENEW_TOKEN: 'unit-renew-token',
    });
    await worker.scheduled({ cron: '0 3 * * 1' }, env, ctx);
    await Promise.all(ctx.pending);

    assert.equal(fetchMock.calls.length, 1);
    const { url, init } = fetchMock.calls[0];
    assert.equal(url, 'https://renew.example.com/watch');
    assert.equal(init.method, 'POST');
    assert.equal(init.headers.authorization, 'Bearer unit-renew-token');
    assert.deepEqual(JSON.parse(init.body), { cron: '0 3 * * 1' });
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});
