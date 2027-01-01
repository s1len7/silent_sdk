# gmail-watch-webhook

Gmail `users.watch()` 푸시(플랜 B)를 받는 Cloudflare Worker 뼈대다.
Gmail → Google Cloud Pub/Sub → 이 Worker → `WEBHOOK_URL` 순서로 알림이 흐른다.

- 텔레메트리·광고 없음
- 실제 도메인·이메일·GCP 프로젝트 ID·토큰은 저장소에 두지 않고, 비밀값은 `wrangler secret put`으로 Cloudflare에 넣는다.

## 동작

- `POST /pubsub?token=<PUBSUB_PUSH_TOKEN>` 또는 `X-PubSub-Token` 헤더로 받는다. 토큰은 해시 비교로 검사한다.
- Pub/Sub 봉투의 `message.data`(base64url JSON)를 풀어 `{emailAddress, historyId}`를 꺼낸다.
- 토큰이 다르면 `401`, 본문 형식이 틀리면 `400`, 설정이 비면 `500`으로 응답한다.
- `ALLOWED_EMAIL`이 있으면 다른 주소는 전달하지 않고 `200 {ignored: "email_not_allowed"}`로 끝낸다(Pub/Sub 재시도 방지).
- 전달 본문은 `WEBHOOK_URL`로 POST한다. 헤더는 `Authorization: Bearer <WEBHOOK_SECRET>`, `X-Signature-256: sha256=<HMAC-SHA256 hex>`.
- 전송은 `ctx.waitUntil()`과 타임아웃(`FORWARD_TIMEOUT_MS`, 기본 5000ms)을 쓴다. 실패는 `event=webhook_forward_failed` 로그로 남는다.
- 주간 크론(`0 3 * * 1`, 월요일 03:00 UTC)이 `scheduled`를 실행한다. `GMAIL_WATCH_RENEW_URL`이 있으면 POST로 호출하고, 없으면 `event=watch_renew_skipped`만 남긴다.

## 플랜 B를 켤 때: 1회 설정

1. Google Cloud 프로젝트(`my-gcp-project`)에서 Gmail API를 켜고 Pub/Sub 주제(`gmail-push-topic`)를 만든다.
2. 그 주제에 Gmail 푸시 발신 서비스 계정의 Pub/Sub 게시자(`roles/pubsub.publisher`) 권한을 준다. ([Gmail API 푸시 알림 안내](https://developers.google.com/gmail/api/guides/push))
3. Pub/Sub 구독을 "푸시" 유형으로 만들고 주소를 `https://<worker-host>/pubsub?token=<PUBSUB_PUSH_TOKEN>`로 넣는다.
4. `users.watch()`를 한 번 호출한다. `gmail.readonly` 범위 OAuth 토큰과 `topicName: projects/my-gcp-project/topics/gmail-push-topic`이 필요하다.
5. 이 폴더에서 시크릿을 넣고 배포한다.

```text
cd devices/cloudflare-worker/projects/gmail-watch-webhook
cp wrangler.toml.example wrangler.toml
wrangler secret put PUBSUB_PUSH_TOKEN
wrangler secret put WEBHOOK_URL
wrangler secret put WEBHOOK_SECRET
wrangler secret put ALLOWED_EMAIL            # 선택: 이 주소의 알림만 전달
wrangler secret put GMAIL_WATCH_RENEW_URL    # 선택: watch 갱신 엔드포인트
wrangler secret put GMAIL_WATCH_RENEW_TOKEN  # 선택: 갱신 엔드포인트 Bearer 토큰
wrangler deploy
```

6. 배포 뒤 Pub/Sub 구독의 푸시 결과와 Worker 로그(`event=pubsub_accepted`, `event=webhook_forwarded`)를 확인한다.

## 7일 갱신

Gmail `users.watch()`는 7일 뒤 만료된다(공식 문서는 하루 1회 이상 갱신을 권장). 이 Worker는 매주 월요일 03:00 UTC 크론으로 `GMAIL_WATCH_RENEW_URL`을 POST 호출한다. 갱신 주체(OAuth 토큰 보관과 `users.watch()` 재호출)는 이 Worker 밖에 두는 별도 서비스/스크립트다. 갱신 설정이 없으면 크론은 로그만 남기고 끝난다.

## 테스트

외부 패키지 없이 Node 22 기본 테스트 러너로 돌린다.

```text
node --test test-worker.mjs
```

## 배포 시 주의

- `wrangler.toml`·`.wrangler/`·`wrangler-account.json`은 `.gitignore`에 등록돼 있어 git이 추적하지 않는다.
- `WEBHOOK_URL`은 예시(`https://hooks.example.com/gmail`)가 아니라 실제 수신 주소를 secret으로 넣는다.
- Cloudflare 토큰은 Vaultwarden `CLOUDFLARE_API_TOKEN` 항목에서 읽는다(비밀값 취급 기준: [SECURITY.md](../../../../SECURITY.md)).
