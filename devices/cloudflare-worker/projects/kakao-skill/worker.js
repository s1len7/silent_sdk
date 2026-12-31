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
export default {
  // Anti-pause: query the health row every 6 hours (wrangler cron trigger).
  async scheduled(event, env, ctx) {
    if (!env.SUPABASE_URL || !env.SUPABASE_PUBLISHABLE_KEY) return;
    await fetch(`${env.SUPABASE_URL}/rest/v1/health?id=eq.1`, {
      method: "PATCH",
      headers: {
        apikey: env.SUPABASE_PUBLISHABLE_KEY,
        Authorization: `Bearer ${env.SUPABASE_PUBLISHABLE_KEY}`,
        "Content-Type": "application/json",
        Prefer: "return=minimal",
      },
      body: JSON.stringify({ checked_at: new Date().toISOString() }),
    });
  },
  async fetch(request, env) {
    if (request.method !== "POST") {
      const url = new URL(request.url);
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
        Authorization: `Bearer ${env.SUPABASE_PUBLISHABLE_KEY}`,
        "Content-Type": "application/json",
        Prefer: "return=minimal",
      },
      body: JSON.stringify({ sender_id: senderId, utterance, reply }),
    });
  } catch (e) {
    console.log(`supabase store failed: ${e}`);
  }
}
