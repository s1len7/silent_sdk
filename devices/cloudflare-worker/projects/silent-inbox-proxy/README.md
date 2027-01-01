# silent-inbox-proxy

silent-inbox 공개 주소를 한 번 더 감싸는 Cloudflare Worker 프록시다.
브라우저 주소창에는 `silent-inbox.s1lentium.workers.dev`만 보이고,
실제 NAS 주소와 포트는 드러나지 않는다.

- 동작: 리다이렉트가 아니라 프록시로 NAS silent-inbox에 넘긴다.
  `/s/<일회용 코드>` 유동 경로는 그대로 전달되고, 리다이렉트 응답의
  주소는 wrapping 호스트로 다시 쓴다.
- 비밀값: 실제 NAS origin 주소는 Worker secret `ORIGIN_URL`에만 둔다.
- 한계: Worker가 NAS에 닿으려면 공유기 포트 전달은 열려 있어야 한다.
  wrapping은 주소 은닉이고 포트 폐쇄가 아니다.
- 요금: Workers 무료 등급 안(하루 10만 요청, 계정 전체 공유).

## 배포

desktop 클론에서 배포하고, 배포 뒤 주소 응답을 확인한다(cloudflare-worker 규칙).
토큰은 Vaultwarden `CLOUDFLARE_API_TOKEN` 항목에서 읽는다(비밀값 취급 기준: [SECURITY.md](../../../../SECURITY.md)).

```powershell
cd devices\cloudflare-worker\projects\silent-inbox-proxy
wrangler secret put ORIGIN_URL
wrangler deploy
```
