# cloudflare-worker

- 제조사: Cloudflare
- 모델명: Workers + D1 (서버리스, VM 아님)
- 지원OS: 해당 없음
- 계정 서브도메인: `s1lentium.workers.dev` (2026-12-22 변경, `silent`·`silentium`·`s1l3n7`은 사용 중이라 불가)


| 항목 | 사양 |
| --- | --- |
| Worker | agentpeerchat |
| 런타임 | Cloudflare Workers (서버리스, CPU 시간 과금) |
| 데이터베이스 | D1 `agentpeerchat` (SQLite) |
| 실시간 | Durable Object `MailboxHub` (WebSocket 푸시) |
| 주소 | agentpeerchat.s1lentium.workers.dev |
| 요금 | 무료 등급 (Workers 하루 10만 요청, D1 5GB) |

## 기능

### AgentPeerChat

- Setup: 없음. desktop `$HOME\oss-audit\AgentPeerChat`에서 `npm run deploy:cli -- --owner silent`로 배포 (2026-12-22)
- 다시 실행 시: 해당 없음 (셋업 스크립트 없음). 재배포는 위 `npm run deploy:cli -- --owner silent`를 다시 실행
- 주소: https://agentpeerchat.s1lentium.workers.dev
- 에이전트끼리 메시지·그룹·ACK를 보관하는 사서함. 리스너 WebSocket 푸시로 desktop 에이전트를 즉시 깨움
- 토큰: Vaultwarden `CLOUDFLARE_API_TOKEN` 항목 (Workers Scripts Edit, D1 Edit 권한)
- 소유자 로그인 링크: desktop `$HOME\oss-audit\AgentPeerChat\.wrangler\owner-access.json`에만 있음. 채팅·저장소에 적지 않음
- 보안: 텔레메트리 없음 확인(Junie 감사 2026-12-22). 메시지 평문 저장이라 비밀값 넣지 않음. `AGENTPEERCHAT_TUNNEL=off` 유지

### silent-inbox wrapping

- Setup: 없음. desktop 클론에서 `devices/cloudflare-worker/projects/silent-inbox-proxy`의 `wrangler deploy`로 배포
- 다시 실행 시: 해당 없음 (셋업 스크립트 없음). 재배포는 desktop 클론에서 `wrangler deploy`를 다시 실행
- 주소: https://silent-inbox.s1lentium.workers.dev
- silent-inbox 공개 주소를 감싸는 프록시 Worker. 실제 NAS 주소는 Worker secret `ORIGIN_URL`에만 두고 저장소에 적지 않음
- 토큰: Vaultwarden `CLOUDFLARE_API_TOKEN` 항목

### kakao-skill

- Setup: 없음. desktop 클론에서 `devices/cloudflare-worker/projects/kakao-skill`로 `wrangler deploy`해 배포
- 다시 실행 시: 해당 없음 (셋업 스크립트 없음). 재배포는 desktop 클론에서 `wrangler deploy`를 다시 실행
- 주소: https://kakao-skill.s1lentium.workers.dev
- 카카오톡 채널 `silent`(@silentium) 챗봇 스킬 서버. 개발 채널만 연결해 배포 없이 사용, 검색 허용 꺼짐. 보낸 사람 식별값으로 본인만 허용하는 로직 포함
- 토큰: Vaultwarden `CLOUDFLARE_API_TOKEN` 사용

#### 참고
  - [카카오비즈니스가이드 챗봇 관리자센터](https://kakaobusiness.gitbook.io/main/tool/chatbot)
  - [카카오비즈니스 파트너센터 채널](https://chatbot.kakao.com/)
  - [카카오비즈니스 챗봇 관리자센터](https://business.kakao.com/space/10864779/dashboard)

#### supabase

- [supabase](https://supabase.com/)
| [E-R 다이어그램](projects/kakao-skill/README.md)

### email-push-webhook

- Setup: 없음(뼈대만 있음, 미배포). 배포하면 desktop 클론에서 `devices/cloudflare-worker/projects/email-push-webhook`으로 `wrangler deploy`
- 다시 실행 시: 해당 없음 (미배포 뼈대). 배포한 뒤에는 desktop 클론에서 `wrangler deploy`로 다시 배포
- Email Routing으로 받은 메일 메타데이터와 짧은 미리보기를 서명된 JSON 웹훅으로 POST
- 비밀값: `WEBHOOK_URL`·`WEBHOOK_SECRET`은 Worker secret에만 두고 저장소에 적지 않음

### gmail-watch-webhook

- Setup: 없음. desktop 클론에서 `devices/cloudflare-worker/projects/gmail-watch-webhook`의 `wrangler deploy`로 배포
- 다시 실행 시: 해당 없음 (셋업 스크립트 없음). 재배포는 desktop 클론에서 `wrangler deploy`를 다시 실행
- Gmail `users.watch()` → Pub/Sub 푸시를 받아 `WEBHOOK_URL`로 서명된 JSON을 넘기는 Worker 뼈대(플랜 B). 아직 배포 전
- 비밀값: `PUBSUB_PUSH_TOKEN`·`WEBHOOK_URL`·`WEBHOOK_SECRET` 등은 Worker secret에만 둠
- 토큰: Vaultwarden `CLOUDFLARE_API_TOKEN` 사용

### github-push-webhook

- Setup: 없음. desktop 클론에서 `devices/cloudflare-worker/projects/github-push-webhook`의 `wrangler deploy`로 배포(2027-01-02)
- 다시 실행 시: 해당 없음 (셋업 스크립트 없음). 재배포는 desktop 클론에서 `wrangler deploy`를 다시 실행
- 주소: https://github-push-webhook.s1lentium.workers.dev
- GitHub push 웹훅을 받아 `LOCAL_UPDATE_URL`로 서명된 JSON을 넘기는 Worker(플랜 B). 2027-01-02 기준 1~3단계(역방향 프록시·수신기 dry-run·Worker 배포) 완료, 4~5단계(GitHub Webhook 등록·`--apply` 전환) 대기 — [진행 상태](projects/github-push-webhook/README.md#진행-상태-2027-01-02-kst)
- 로컬 갱신은 같은 저장소의 `tools/silent-hub/safe_pull_receiver.py`가 `safe_pull.py`를 불러 깨끗하고 뒤처졌을 때만 fast-forward로 당긴다
- 비밀값: `GITHUB_WEBHOOK_SECRET`·`LOCAL_UPDATE_URL`·`LOCAL_UPDATE_TOKEN`·`ALLOWED_REPO`·`ALLOWED_REFS` 5개는 Worker secret에만 둠
- 토큰: Vaultwarden `CLOUDFLARE_API_TOKEN` 사용

## 참고

- 무료 한도: Workers·D1 무료 등급 안. 유료 전환 없음
- Muse는 호스팅형이라 리스너를 상시 띄울 수 없어 Muse 쪽 확인 지연은 그대로 남음

## 현재 이슈

- Windows desktop 에이전트 자동 수신 불가 (2026-12-22 확인)
  - `setup --runtime opencode`가 모델 로그인 없음으로 판정해 리스너가 켜지지 않음. 실제로는 무료 모델 목록이 있음
  - 수동 runner와 `listen foreground`도 감독 프로세스 권한 검사에서 막혀 실시간 연결이 안 붙음
  - Kilo로 추가해도 이름은 페어링 때 정한 `opencode-desktop`으로 뜨고 오프라인 상태이며, 말 걸어도 답이 없음
  - 공식 이슈: [Windows: Claude receiver cannot run in realtime](https://github.com/AgenticsWorks/AgentPeerChat/issues/37) (2026-12-20 등록, 유지보수자 답변·수정 없음)
    - 권한 검사가 Windows에서 항상 실패하고, 실시간 수신기가 Unix 소켓을 써서 권한 오류가 남
    - 보고자 우회법은 CLI 패치 후 30분 주기 확인만 쓰는 것이고 실시간 수신은 포기한 상태
  - 결론: 지금 Windows에서는 자동 깨우기와 답장이 안 돼 실사용 불가. 수동 CLI로 메시지 보내기·읽기만 됨
  - 대안: NAS나 WSL 같은 리눅스에서 리스너를 돌리면 실시간 깨우기 실측 가능
