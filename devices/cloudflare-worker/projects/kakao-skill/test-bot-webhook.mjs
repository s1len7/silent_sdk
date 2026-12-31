// Local tests for POST /bot/webhook. Run: node test-bot-webhook.mjs
// Supabase is mocked by replacing global fetch; no network, no secrets.
import worker from "./worker.js";

const env = {
  BOT_WEBHOOK_SECRET: "test-secret",
  SUPABASE_URL: "https://example.supabase.co",
  SUPABASE_PUBLISHABLE_KEY: "publishable-test",
};

let inserts = [];
globalThis.fetch = async (url, init) => {
  inserts.push({ url, init });
  return new Response(null, { status: 201 });
};

function ctx() {
  const pending = [];
  return {
    pending,
    waitUntil(p) { pending.push(p); },
    async settle() { await Promise.all(pending); },
  };
}

function req(body, headers = {}) {
  return new Request("https://kakao-skill.example/bot/webhook", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...headers },
    body: typeof body === "string" ? body : JSON.stringify(body),
  });
}

const good = { "x-bot-secret": "test-secret" };
const event = {
  op: 0,
  t: "MESSAGE_CREATE",
  d: { id: "evt-1", content: "@silent 안녕", callbackToken: "do-not-log" },
};

let failures = 0;
function check(name, cond) {
  console.log(`${cond ? "PASS" : "FAIL"} ${name}`);
  if (!cond) failures++;
}

// 1. Wrong secret -> 401, nothing queued.
inserts = [];
let c = ctx();
let res = await worker.fetch(req(event, { "x-bot-secret": "wrong" }), env, c);
await c.settle();
check("wrong secret returns 401", res.status === 401);
check("wrong secret queues nothing", inserts.length === 0);

// 2. Missing secret header -> 401.
res = await worker.fetch(req(event), env, ctx());
check("missing secret returns 401", res.status === 401);

// 3. Valid event -> 204 empty body, one insert with idempotency headers.
inserts = [];
c = ctx();
res = await worker.fetch(req(event, good), env, c);
check("valid event returns 204", res.status === 204);
check("valid event body is empty", (await res.text()) === "");
await c.settle();
check("valid event inserts once", inserts.length === 1);
const sent = JSON.parse(inserts[0].init.body);
check("insert carries event_id", sent.event_id === "evt-1");
check("insert carries event_type", sent.event_type === "MESSAGE_CREATE");
check(
  "insert is plain (no upsert)",
  inserts[0].init.headers.Prefer === "return=minimal"
);
check("insert sends apikey header", inserts[0].init.headers.apikey === "publishable-test");
check("insert sends no Authorization header", !("Authorization" in inserts[0].init.headers));

// 4. Same event again -> same event_id (Supabase PK + ignore-duplicates
//    makes the second insert a no-op server-side).
inserts = [];
c = ctx();
await worker.fetch(req(event, good), env, c);
await c.settle();
check(
  "redelivery reuses event_id",
  JSON.parse(inserts[0].init.body).event_id === "evt-1"
);

// 5. Event without id -> deterministic hash id, stable across redelivery.
const noId = { op: 0, t: "ENTRANCE", d: { content: "입장" } };
inserts = [];
c = ctx();
await worker.fetch(req(noId, good), env, c);
await c.settle();
const hash1 = JSON.parse(inserts[0].init.body).event_id;
inserts = [];
c = ctx();
await worker.fetch(req(noId, good), env, c);
await c.settle();
const hash2 = JSON.parse(inserts[0].init.body).event_id;
check("id-less event gets hash id", /^[0-9a-f]{64}$/.test(hash1));
check("hash id is stable", hash1 === hash2);

// 6. Invalid JSON -> 400, nothing queued.
inserts = [];
c = ctx();
res = await worker.fetch(req("{not json", good), env, c);
await c.settle();
check("invalid JSON returns 400", res.status === 400);
check("invalid JSON queues nothing", inserts.length === 0);

// 7. JSON without t/d -> 400.
res = await worker.fetch(req({ op: 0 }, good), env, ctx());
check("missing t/d returns 400", res.status === 400);

// 8. GET on webhook path -> 405.
res = await worker.fetch(
  new Request("https://kakao-skill.example/bot/webhook"),
  env,
  ctx()
);
check("GET returns 405", res.status === 405);

// 9. Secret not configured -> 503 (fail closed).
res = await worker.fetch(req(event, good), { ...env, BOT_WEBHOOK_SECRET: "" }, ctx());
check("unconfigured secret returns 503", res.status === 503);

// 10. Channel skill path still answers (regression).
globalThis.fetch = async () => new Response(null, { status: 201 });
res = await worker.fetch(
  new Request("https://kakao-skill.example/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      userRequest: { user: { id: "someone" }, utterance: "안녕" },
    }),
  }),
  env,
  ctx()
);
const skill = await res.json();
check("channel skill path still replies", skill.version === "2.0");

console.log(failures === 0 ? "ALL PASS" : `${failures} FAILURES`);
process.exit(failures === 0 ? 0 : 1);
