# email-push-webhook

Cloudflare Email Routing으로 받은 메일을 요약해 웹훅으로 POST하는 Worker 뼈대다.
비밀값은 저장소에 두지 않고, 배포 전에는 아무 메일도 보내지 않는다.

- 파일: [worker.js](worker.js), [wrangler.toml.example](wrangler.toml.example), [test-worker.mjs](test-worker.mjs)
- 요금: Workers 무료 등급 안(하루 10만 요청, 계정 전체 공유)
- 텔레메트리·광고: 없음

## 동작

1. 받은 메일에서 `from`, `to`, `subject`, `messageId`, `date`, `size`, 첨부 메타데이터(`filename`, `contentType`, `size`), 짧은 텍스트 미리보기를 뽑는다.
2. `ALLOWED_TO`·`ALLOWED_FROM`이 있으면 허용 목록에 없는 메일은 `setReject`로 거절한다.
   - 쉼표·공백으로 구분하고 대소문자를 가리지 않는다. 정확한 주소, `*@example.com`·`@example.com`(도메인 일치), `*`(전체 허용)을 쓴다. 비우면 모두 허용.
3. `WEBHOOK_URL`로 JSON을 POST한다. `WEBHOOK_SECRET`이 있으면 `Authorization: Bearer <secret>`과 `X-Signature-256: sha256=<본문 HMAC-SHA256 hex>`을 함께 보낸다.
4. 제한 시간은 `WEBHOOK_TIMEOUT_MS`이며 `AbortSignal.timeout`으로 끊는다.
5. 실패 처리
   - `FORWARD_TO`가 있으면 실패한 메일을 그 주소로 전달한다(`X-Email-Push-Fallback` 헤더에 사유).
   - `FORWARD_TO`가 없고 웹훅이 일시 실패하면 예외를 던져 발신 서버가 4xx로 재시도하게 둔다.
   - `WEBHOOK_URL`이 없으면 `FORWARD_TO`로 보내고, 그것도 없으면 `setReject`로 거절한다.
6. 로그는 `event=` logfmt 한 줄이며 본문·미리보기·비밀값은 남기지 않는다 (`email_received`, `webhook_sent`, `webhook_failed`, `forwarded`, `email_rejected` 등).

### 웹훅 payload 예시

```json
{
  "event": "email.received",
  "schemaVersion": 1,
  "receivedAt": "2026-12-31T10:00:00.000Z",
  "from": "sender@example.com",
  "to": "owner@example.com",
  "subject": "Test subject",
  "messageId": "<msg-1@example.com>",
  "date": "Thu, 31 Dec 2026 10:00:00 +0900",
  "size": 1024,
  "rawTruncated": false,
  "attachments": [{ "filename": "report.pdf", "contentType": "application/pdf", "size": 8 }],
  "attachmentsTruncated": false,
  "preview": "Hello\nsecond line",
  "previewTruncated": false
}
```

## 환경 변수

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `WEBHOOK_URL` | 없음(secret) | 웹훅 수신 주소. Worker secret으로 넣는다 |
| `WEBHOOK_SECRET` | 없음(secret) | Bearer·HMAC 서명에 쓰는 공유 비밀값 |
| `ALLOWED_TO` | 빈 값 | 수신자 허용 목록. 빈 값이면 모두 허용 |
| `ALLOWED_FROM` | 빈 값 | 발신자 허용 목록. 빈 값이면 모두 허용 |
| `FORWARD_TO` | 빈 값 | 실패·미설정 시 전달할 주소 |
| `PREVIEW_MAX_CHARS` | `500` | 미리보기 최대 글자 수. `0`이면 원문을 읽지 않음 |
| `RAW_SCAN_MAX_BYTES` | `65536` | 원문에서 읽을 최대 바이트(1024..1048576) |
| `WEBHOOK_TIMEOUT_MS` | `10000` | 웹훅 제한 시간(ms, 100..30000) |

## 배포 순서

1. Cloudflare 대시보드 → 해당 도메인 → **Email** → **Email Routing** 활성화(MX·SPF 레코드 자동 추가) → **Routing rules** → **Catch-all** → **Send to a Worker** → `email-push-webhook` 선택.
2. desktop 클론에서 이 폴더로 이동해 설정을 복사하고 값을 채운 뒤 배포한다.
   ```powershell
   cd devices\cloudflare-worker\projects\email-push-webhook
   Copy-Item wrangler.toml.example wrangler.toml
   wrangler deploy
   ```
3. 비밀값은 Cloudflare Worker secret에만 넣는다(Vaultwarden에 보관; 취급 기준은 [SECURITY.md](../../../../SECURITY.md)).
   ```powershell
   wrangler secret put WEBHOOK_URL
   wrangler secret put WEBHOOK_SECRET
   ```
4. 휴대폰에서 시험 메일을 보낸 뒤 Worker 로그에 `event=webhook_sent`가 찍히는지, 수신기가 2xx로 응답하는지 확인한다.

## CLI 에이전트 웹훅 수신기 메모

- 수신 서버는 `POST` 본문을 그대로 읽어 2xx로 응답해야 한다. 제한 시간 안에 응답하지 않으면 재시도가 올 수 있다.
- 서명 검증: 원문 본문 바이트로 `HMAC-SHA256(secret)`을 계산해 `X-Signature-256`의 `sha256=<hex>`와 상수 시간 비교한다. 또는 `Authorization: Bearer <secret>`을 같은 방식으로 비교한다.
- 중복 제거가 필요하면 `messageId`와 `to`를 함께 키로 쓴다(발신자가 `Message-ID`를 생략하거나 재사용할 수 있음).

## 시험

Node 22 이상이면 의존성 설치 없이 돈다.

```powershell
node --test devices/cloudflare-worker/projects/email-push-webhook/test-worker.mjs
```

허용 목록, payload 모양, HMAC 서명, 시간 초과·오류 처리, 미리보기·메타데이터 절단을 검사한다.
