// KakaoTalk channel chatbot skill server.
// Kakao sends POST JSON; reply in skill response format (version 2.0).
//
// Request fields used here:
//   userRequest.user.id   - sender identifier (per-bot pseudonymous ID,
//                           not a real name or phone number)
//   userRequest.utterance - message text the user sent
//   bot.id                - which bot received the message
//   userRequest.callbackUrl - address for a late reply (callback),
//                           usable once within 5 minutes when the skill
//                           response sets useCallback; not used yet
//
// Secrets/vars:
//   ALLOWED_USER_ID         - owner's userRequest.user.id; until set, the
//                             reply shows a masked sender ID for registration
//   AZURE_TRANSLATOR_KEY    - Azure AI Translator key (secret)
//   AZURE_TRANSLATOR_REGION - Azure resource region, e.g. koreacentral
//   BOT_WEBHOOK_SECRET      - group bot webhook custom header value (secret);
//                             Kakao console webhook header x-bot-secret
//                             must carry the same value
//
// Group bot webhook: POST /bot/webhook receives DISPATCH events
// ({ op, t, d }), answers 204 with no body right away (Kakao requires a
// 2xx within 1 second), and queues the event in Supabase bot_events via
// ctx.waitUntil so queueing never blocks the ack. The Oracle worker polls
// bot_events and sends the callback reply; that part is not in this file.
// d.callbackToken is a secret: never log the payload.
export default {
  // Anti-pause: query the health row every 6 hours (wrangler cron trigger).
  async scheduled(event, env, ctx) {
    if (!env.SUPABASE_URL || !env.SUPABASE_PUBLISHABLE_KEY) return;
    await fetch(`${env.SUPABASE_URL}/rest/v1/health?id=eq.1`, {
      method: "PATCH",
      headers: {
        apikey: env.SUPABASE_PUBLISHABLE_KEY,
        "Content-Type": "application/json",
        Prefer: "return=minimal",
      },
      body: JSON.stringify({ checked_at: new Date().toISOString() }),
    });
  },
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname === "/bot/webhook") {
      return handleBotWebhook(request, env, ctx);
    }
    if (request.method !== "POST") {
      if (url.pathname === "/last-id" && env.ADMIN_TOKEN &&
          request.headers.get("x-admin-token") === env.ADMIN_TOKEN) {
        const hit = await caches.default.match("https://kakao-skill/last-sender-id");
        return new Response(hit ? await hit.text() : "", { status: 200 });
      }
      return new Response("kakao-skill ok", { status: 200 });
    }
    let body = {};
    try {
      body = await request.json();
    } catch {} // not JSON: treat as empty body (GET probe or malformed request)
    const senderId = body?.userRequest?.user?.id ?? "";
    const utterance = body?.userRequest?.utterance ?? "";

    let text;
    if (env.REGISTER_CODE && utterance.trim() === env.REGISTER_CODE) {
      await env.DB.prepare(
        "CREATE TABLE IF NOT EXISTS kakao_owner (id TEXT PRIMARY KEY)"
      ).run();
      await env.DB.prepare("INSERT OR IGNORE INTO kakao_owner (id) VALUES (?)")
        .bind(senderId)
        .run();
      text = "[info] verified";
    } else if (await isOwner(senderId, env)) {
      text = await translateKoToVi(utterance, env);
    } else {
      text = "[error] unidentified";
    }
    await storeMessage(senderId, utterance, text, env);
    return Response.json({
      version: "2.0",
      template: { outputs: [{ simpleText: { text } }] },
    });
  },
};

async function translateKoToVi(text, env) {
  if (!text) return "[error] empty message";
  const url =
    "https://api.cognitive.microsofttranslator.com/translate?api-version=3.0&from=ko&to=vi";
  const res = await fetch(url, {
    method: "POST",
    headers: {
      "Ocp-Apim-Subscription-Key": env.AZURE_TRANSLATOR_KEY,
      "Ocp-Apim-Subscription-Region": env.AZURE_TRANSLATOR_REGION,
      "Content-Type": "application/json",
    },
    body: JSON.stringify([{ text }]),
  });
  if (!res.ok) return `[error] translate failed: ${res.status}`;
  const data = await res.json();
  return data?.[0]?.translations?.[0]?.text ?? "[error] empty translation";
}

async function isOwner(senderId, env) {
  if (!senderId || !env.DB) return false;
  try {
    const row = await env.DB.prepare("SELECT id FROM kakao_owner WHERE id = ?")
      .bind(senderId)
      .first();
    return !!row;
  } catch {
    return false;
  }
}

// Store every received message in Supabase (table: kakao_messages).
// Uses PostgREST with the publishable key from Worker secrets; RLS allows anon insert only; failures are
// logged only, never block the reply.
async function storeMessage(senderId, utterance, reply, env) {
  if (!env.SUPABASE_URL || !env.SUPABASE_PUBLISHABLE_KEY) return;
  try {
    await fetch(`${env.SUPABASE_URL}/rest/v1/kakao_messages`, {
      method: "POST",
      headers: {
        apikey: env.SUPABASE_PUBLISHABLE_KEY,
        "Content-Type": "application/json",
        Prefer: "return=minimal",
      },
      body: JSON.stringify({ sender_id: senderId, utterance, reply }),
    });
  } catch (e) {
    console.log(`supabase store failed: ${e}`);
  }
}

// --- Group bot webhook -------------------------------------------------

async function handleBotWebhook(request, env, ctx) {
  if (request.method !== "POST") {
    return new Response(null, { status: 405 });
  }
  if (!env.BOT_WEBHOOK_SECRET || !env.SUPABASE_URL ||
      !env.SUPABASE_PUBLISHABLE_KEY) {
    // Fail closed: without the secret or the queue we cannot accept events.
    console.log("bot webhook not configured");
    return new Response(null, { status: 503 });
  }
  const given = request.headers.get("x-bot-secret") ?? "";
  if (!timingSafeEqual(given, env.BOT_WEBHOOK_SECRET)) {
    return new Response(null, { status: 401 });
  }
  let body;
  try {
    body = await request.json();
  } catch {
    return new Response(null, { status: 400 });
  }
  if (!body || typeof body.t !== "string" || !body.d ||
      typeof body.d !== "object") {
    return new Response(null, { status: 400 });
  }
  // Ack first (204, no body); queue in the background so a slow Supabase
  // round trip cannot break Kakao's 1 second deadline.
  ctx.waitUntil(enqueueBotEvent(body, env));
  return new Response(null, { status: 204 });
}

function timingSafeEqual(a, b) {
  const enc = new TextEncoder();
  const ab = enc.encode(a);
  const bb = enc.encode(b);
  if (ab.length !== bb.length) return false;
  let diff = 0;
  for (let i = 0; i < ab.length; i++) diff |= ab[i] ^ bb[i];
  return diff === 0;
}

// Publishable keys (sb_publishable_...) are not JWTs: send apikey only,
// never Authorization: Bearer, or PostgREST answers 401.
// Insert one DISPATCH event into Supabase bot_events. event_id is the
// primary key; a duplicate insert answers 409 and is ignored, so
// so the same event is queued at most once. Falls back to a SHA-256 of
// the payload when the event carries no id of its own.
async function enqueueBotEvent(body, env) {
  try {
    const eventId = body.d.id ?? body.id ?? (await payloadHash(body));
    const res = await fetch(`${env.SUPABASE_URL}/rest/v1/bot_events`, {
      method: "POST",
      headers: {
        apikey: env.SUPABASE_PUBLISHABLE_KEY,
        "Content-Type": "application/json",
        Prefer: "return=minimal",
      },
      body: JSON.stringify({
        event_id: String(eventId),
        event_type: body.t,
        payload: body.d,
      }),
    });
    if (res.status === 409) {
      // Duplicate event_id: redelivery of an already queued event.
      // Plain insert + 409 instead of ignore-duplicates upsert, which
      // violates the insert-only RLS policy (42501).
      return;
    }
    if (!res.ok) {
      // Status and PostgREST error only: the payload holds callbackToken,
      // never log it. The error body names the cause (key, grant, RLS).
      const err = await res.text().catch(() => "");
      console.log(`bot_events insert failed: ${res.status} ${err.slice(0, 200)}`);
    }
  } catch (e) {
    console.log(`bot_events insert failed: ${e.name}`);
  }
}

async function payloadHash(body) {
  const data = new TextEncoder().encode(JSON.stringify(body));
  const digest = await crypto.subtle.digest("SHA-256", data);
  return [...new Uint8Array(digest)]
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}
