# github-push-webhook

GitHub 저장소에 push가 들어오면 Cloudflare Worker가 서명을 확인하고 로컬 업데이트 엔드포인트로 바로 알려 주는 뼈대다.
GitHub → 이 Worker → `LOCAL_UPDATE_URL` 순서로 알림이 흐른다.

- 텔레메트리·광고 없음
- 실제 도메인·저장소 이름·토큰은 저장소에 두지 않고, 비밀값은 `wrangler secret put`으로 Cloudflare에 넣는다.

## 동작

- `POST /webhook`만 받는다. 다른 경로는 `404`, 다른 메서드는 `405`다.
- `X-Hub-Signature-256: sha256=<hex>`을 `GITHUB_WEBHOOK_SECRET`으로 원문 본문의 HMAC-SHA256과 상수 시간 비교로 검사한다. 없거나 다르면 `401`, 비밀값이 비면 `500`.
- `X-GitHub-Event: ping`이면 전달 없이 `200 {ok:true, event:"ping"}`로 답한다.
- `push`는 `ALLOWED_REFS`(기본 `refs/heads/main`, 쉼표로 여러 개)와 선택 `ALLOWED_REPO`(`owner/name` 정확히 일치)로 거른다. 맞지 않으면 전달하지 않고 `200 {ignored:...}`로 끝내 GitHub 재시도를 막는다.
- 통과한 push는 `{source:"github-push", repo, ref, before, after, deliveryId, headCommitMessage, receivedAt}` JSON을 `LOCAL_UPDATE_URL`로 POST한다. 헤더는 `Authorization: Bearer <LOCAL_UPDATE_TOKEN>`, `X-Signature-256: sha256=<LOCAL_UPDATE_TOKEN HMAC-SHA256 hex>`.
- 전송은 `ctx.waitUntil()`과 타임아웃(`FORWARD_TIMEOUT_MS`, 기본 5000ms)을 쓴다. 실패는 `event=webhook_forward_failed` 로그로 남고 응답은 200 그대로다.
- 로그는 `event=` logfmt 한 줄이고 비밀값은 남기지 않는다.

## 켤 때: 아이폰에서 순서대로

1. GitHub 저장소 → Settings → Webhooks → Add webhook.
   - Payload URL: 배포 뒤 나온 Worker 주소 + `/webhook` (예: `https://<worker-host>/webhook`)
   - Content type: `application/json`
   - Secret: 길고 무작위인 값 하나를 정해 넣는다(`GITHUB_WEBHOOK_SECRET`와 같은 값).
   - Which events would you like to trigger this webhook? → **Just the push event**만 고른다.
2. 컴퓨터의 desktop 클론에서 이 폴더로 가 비밀값을 넣고 배포한다.

```text
cd devices/cloudflare-worker/projects/github-push-webhook
cp wrangler.toml.example wrangler.toml
wrangler secret put GITHUB_WEBHOOK_SECRET
wrangler secret put LOCAL_UPDATE_URL
wrangler secret put LOCAL_UPDATE_TOKEN
wrangler secret put ALLOWED_REPO           # 선택: 이 저장소만 전달
wrangler secret put ALLOWED_REFS           # 선택: 기본 refs/heads/main
wrangler deploy
```

3. GitHub Webhook 화면의 Recent Deliveries에서 ping이 `200`인지 확인한다. Worker 로그에 `event=webhook_ping`이 보이면 연결된 것이다.
4. 화면에 **Redeliver**가 있으면 한 번 눌러 `event=webhook_accepted` → `event=webhook_forwarded`가 찍히는지 본다.

## 테스트

외부 패키지 없이 Node 22 기본 테스트 러너로 돌린다.

```text
node --test test-worker.mjs
```

## 배포 시 주의

- `wrangler.toml`·`.wrangler/`·`wrangler-account.json`은 `.gitignore`에 등록돼 있어 git이 추적하지 않는다.
- `LOCAL_UPDATE_URL`은 예시(`https://local-update.example.com/update`)가 아니라 실제 수신 주소를 secret으로 넣는다.
- Cloudflare 토큰은 Vaultwarden `CLOUDFLARE_API_TOKEN` 항목에서 읽는다(비밀값 취급 기준: [SECURITY.md](../../../../SECURITY.md)).
- 이 Worker는 알림만 넘긴다. 실제로 안전하게 당기는 일은 `tools/silent-hub/safe_pull.py`가 맡는다(깨끗하고 뒤처졌을 때만 fast-forward).
