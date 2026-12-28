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
// ALLOWED_USER_ID (Worker var/secret): the owner's userRequest.user.id.
// Until it is set, the reply shows the sender ID so it can be registered.
export default {
  async fetch(request, env) {
    if (request.method !== "POST") {
      return new Response("kakao-skill ok", { status: 200 });
    }
    let body = {};
    try {
      body = await request.json();
    } catch {}
    const senderId = body?.userRequest?.user?.id ?? "";
    const utterance = body?.userRequest?.utterance ?? "";

    let text;
    if (!env.ALLOWED_USER_ID) {
      text = `[info] sender id: ${senderId.slice(0, 4)}****`;
      console.log(`sender id full: ${senderId}`);
    } else if (senderId === env.ALLOWED_USER_ID) {
      text = `[info] verified: ${utterance}`;
    } else {
      text = "[error] unidentified";
    }
    return Response.json({
      version: "2.0",
      template: { outputs: [{ simpleText: { text } }] },
    });
  },
};
