// github-push-webhook Worker 단위 테스트. 외부 패키지 없이 `node --test test-worker.mjs`로 실행한다.
import test from 'node:test';
import assert from 'node:assert/strict';
import { createHmac } from 'node:crypto';

import worker from './worker.js';

const WEBHOOK_SECRET = 'unit-webhook-secret';
const LOCAL_UPDATE_URL = 'https://local-update.example.com/update';
const LOCAL_UPDATE_TOKEN = 'unit-update-token';
const ALLOWED_REPO = 'owner/my-repo';

function makeEnv(overrides = {}) {
  return {
    GITHUB_WEBHOOK_SECRET: WEBHOOK_SECRET,
    LOCAL_UPDATE_URL,
    LOCAL_UPDATE_TOKEN,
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

function makePushPayload(overrides = {}) {
  return {
    ref: 'refs/heads/main',
    before: '1111111111111111111111111111111111111111',
    after: '2222222222222222222222222222222222222222',
    repository: { full_name: ALLOWED_REPO },
    head_commit: { message: 'feat: add webhook forwarder\n\nlonger description' },
    ...overrides,
  };
}

function sign(body, secret = WEBHOOK_SECRET) {
  return `sha256=${createHmac('sha256', secret).update(body).digest('hex')}`;
}

function webhookRequest(payload, options = {}) {
  const {
    event = 'push',
    deliveryId = 'delivery-1',
    signature,
    secret = WEBHOOK_SECRET,
    method = 'POST',
    rawBody,
    path = '/webhook',
    omitSignature = false,
  } = options;
  const body = method === 'GET' ? undefined : (rawBody ?? JSON.stringify(payload));
  const headers = { 'content-type': 'application/json', 'x-github-event': event };
  if (deliveryId) headers['x-github-delivery'] = deliveryId;
  if (!omitSignature && body !== undefined) headers['x-hub-signature-256'] = signature ?? sign(body, secret);
  return new Request(`https://worker.example.com${path}`, { method, headers, body });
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

test('valid push is accepted and forwarded with bearer token and HMAC signature', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const response = await worker.fetch(webhookRequest(makePushPayload()), makeEnv(), ctx);

    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), { ok: true, event: 'push' });
    await Promise.all(ctx.pending);

    assert.equal(fetchMock.calls.length, 1);
    const { url, init } = fetchMock.calls[0];
    assert.equal(url, LOCAL_UPDATE_URL);
    assert.equal(init.method, 'POST');
    assert.equal(init.headers.authorization, `Bearer ${LOCAL_UPDATE_TOKEN}`);

    const forwarded = JSON.parse(init.body);
    assert.equal(forwarded.source, 'github-push');
    assert.equal(forwarded.repo, ALLOWED_REPO);
    assert.equal(forwarded.ref, 'refs/heads/main');
    assert.equal(forwarded.before, '1111111111111111111111111111111111111111');
    assert.equal(forwarded.after, '2222222222222222222222222222222222222222');
    assert.equal(forwarded.deliveryId, 'delivery-1');
    assert.equal(forwarded.headCommitMessage, 'feat: add webhook forwarder');
    assert.ok(Number.isFinite(Date.parse(forwarded.receivedAt)));

    const expectedSignature = createHmac('sha256', LOCAL_UPDATE_TOKEN).update(init.body).digest('hex');
    assert.equal(init.headers['x-signature-256'], `sha256=${expectedSignature}`);
    assert.ok(consoleMock.lines.some((line) => line.includes('event=webhook_forwarded')));
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('ping event returns 200 without needing forwarding config', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const response = await worker.fetch(
      webhookRequest({ zen: 'hello', hook_id: 1 }, { event: 'ping' }),
      makeEnv({ LOCAL_UPDATE_URL: '', LOCAL_UPDATE_TOKEN: '' }),
      ctx,
    );

    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), { ok: true, event: 'ping' });
    await Promise.all(ctx.pending);
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('bad or missing signature is rejected with 401 and nothing is forwarded', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const bad = await worker.fetch(
      webhookRequest(makePushPayload(), { signature: sign('tampered-body') }),
      makeEnv(),
      makeCtx(),
    );
    assert.equal(bad.status, 401);
    assert.deepEqual(await bad.json(), { ok: false, error: 'unauthorized' });

    const malformed = await worker.fetch(
      webhookRequest(makePushPayload(), { signature: 'sha256=not-hex' }),
      makeEnv(),
      makeCtx(),
    );
    assert.equal(malformed.status, 401);

    const missing = await worker.fetch(
      webhookRequest(makePushPayload(), { omitSignature: true }),
      makeEnv(),
      makeCtx(),
    );
    assert.equal(missing.status, 401);
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('missing GITHUB_WEBHOOK_SECRET returns 500', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const response = await worker.fetch(
      webhookRequest(makePushPayload()),
      makeEnv({ GITHUB_WEBHOOK_SECRET: '' }),
      makeCtx(),
    );

    assert.equal(response.status, 500);
    assert.deepEqual(await response.json(), { ok: false, error: 'secret_not_configured' });
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('ref outside ALLOWED_REFS is ignored with 200 and not forwarded', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const response = await worker.fetch(
      webhookRequest(makePushPayload({ ref: 'refs/heads/feature/demo' })),
      makeEnv({ ALLOWED_REFS: 'refs/heads/main, refs/heads/release' }),
      ctx,
    );

    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), { ok: true, ignored: 'ref_not_allowed' });
    await Promise.all(ctx.pending);
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('comma-separated ALLOWED_REFS accepts a listed ref', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const response = await worker.fetch(
      webhookRequest(makePushPayload({ ref: 'refs/heads/release' })),
      makeEnv({ ALLOWED_REFS: 'refs/heads/main, refs/heads/release' }),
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

test('repository outside ALLOWED_REPO is ignored with 200 and not forwarded', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const ignored = await worker.fetch(
      webhookRequest(makePushPayload({ repository: { full_name: 'owner/other-repo' } })),
      makeEnv({ ALLOWED_REPO }),
      ctx,
    );

    assert.equal(ignored.status, 200);
    assert.deepEqual(await ignored.json(), { ok: true, ignored: 'repo_not_allowed' });
    await Promise.all(ctx.pending);
    assert.equal(fetchMock.calls.length, 0);

    const acceptCtx = makeCtx();
    const accepted = await worker.fetch(
      webhookRequest(makePushPayload()),
      makeEnv({ ALLOWED_REPO }),
      acceptCtx,
    );
    assert.equal(accepted.status, 200);
    await Promise.all(acceptCtx.pending);
    assert.equal(fetchMock.calls.length, 1);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('non-POST /webhook returns 405 and unknown paths return 404', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const notAllowed = await worker.fetch(webhookRequest(undefined, { method: 'GET' }), makeEnv(), makeCtx());
    assert.equal(notAllowed.status, 405);
    assert.equal(notAllowed.headers.get('allow'), 'POST');

    const notFound = await worker.fetch(
      webhookRequest(makePushPayload(), { path: '/other' }),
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

test('malformed JSON returns 400 and unsupported events are ignored', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const badJson = await worker.fetch(
      webhookRequest(undefined, { rawBody: '{not-json' }),
      makeEnv(),
      makeCtx(),
    );
    assert.equal(badJson.status, 400);
    assert.deepEqual(await badJson.json(), { ok: false, error: 'invalid_json' });

    const otherEvent = await worker.fetch(
      webhookRequest({ action: 'opened' }, { event: 'issues' }),
      makeEnv(),
      makeCtx(),
    );
    assert.equal(otherEvent.status, 200);
    assert.deepEqual(await otherEvent.json(), { ok: true, ignored: 'event_not_supported' });
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('missing LOCAL_UPDATE_URL or LOCAL_UPDATE_TOKEN returns 500', async () => {
  const fetchMock = mockFetch();
  const consoleMock = captureConsole();
  try {
    const noUrl = await worker.fetch(
      webhookRequest(makePushPayload()),
      makeEnv({ LOCAL_UPDATE_URL: '' }),
      makeCtx(),
    );
    assert.equal(noUrl.status, 500);
    assert.deepEqual(await noUrl.json(), { ok: false, error: 'forward_not_configured' });

    const noToken = await worker.fetch(
      webhookRequest(makePushPayload()),
      makeEnv({ LOCAL_UPDATE_TOKEN: '' }),
      makeCtx(),
    );
    assert.equal(noToken.status, 500);
    assert.equal(fetchMock.calls.length, 0);
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});

test('forwarding failure is logged and logs never contain secrets', async () => {
  const fetchMock = mockFetch(() => {
    throw new Error('network down');
  });
  const consoleMock = captureConsole();
  try {
    const ctx = makeCtx();
    const response = await worker.fetch(webhookRequest(makePushPayload()), makeEnv(), ctx);

    assert.equal(response.status, 200);
    await Promise.all(ctx.pending);
    assert.equal(fetchMock.calls.length, 1);
    assert.ok(consoleMock.lines.some((line) => line.includes('event=webhook_forward_failed')));
    for (const line of consoleMock.lines) {
      assert.ok(!line.includes(WEBHOOK_SECRET));
      assert.ok(!line.includes(LOCAL_UPDATE_TOKEN));
    }
  } finally {
    fetchMock.restore();
    consoleMock.restore();
  }
});
