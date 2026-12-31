# tools

장비 셋업과 별개로 쓰는 도구 모음이다. 각 도구의 실행법은 폴더 안 `README.md`를 보며, 사람도 바로 실행할 수 있도록 원샷 실행 파일(`run.bat` / `run.sh` 등)을 함께 둔다. (규칙 정본: [`.agents/rules/coding-and-logging.md`](../.agents/rules/coding-and-logging.md) §7~§9)

```mermaid
flowchart LR
    T[tools/] --> A[에이전트·자동화<br/>agent-bridge · agent-auto-resume<br/>headless-agent · claude-switch · happy · channel-ops]
    T --> I[원격·인프라·보안<br/>remote-mcp · bw-session<br/>ddns · ssh-key-backup · decrypt-log · quick-tunnel]
    T --> D[저장소·문서·앱<br/>silent-update-repository · doctor<br/>m11 · m11-opentui · codyssey · silent-tray]
```

## 1. 에이전트·자동화

| 도구 | 설명 |
| --- | --- |
| [agent-auto-resume](agent-auto-resume/README.md) | 무료 한도 초기화·예약 시각에 맞춰 대기 중인 에이전트 작업을 깨워 재개 |
| [claude-switch](claude-switch/README.md) | `~/.claude` 설정은 공유하고 환경변수만 `FreeLLMAPI` ↔ `Codyssey`로 전환 |
| [channel-ops](channel-ops/README.md) | Discord 채널 백업·아카이브(삭제 없음)·새 채널 생성, 기본 드라이런 |
| [fluent-korean](fluent-korean/README.md) | 에이전트별 전역 지침 파일에 완전한 한국어 문장 지침 블록을 넣고 빼는 도구 |
| [happy](happy/README.md) | Happy CLI 데몬을 백그라운드로 실행 |
| [headless-agent](headless-agent/README.md) | Junie, Cline 등을 콘솔 창 없이 예약 작업으로 등록 |
| [agent-sessions](agent-sessions/README.md) | 에이전트별 세션 위치를 찾아 목록·내용을 읽는 도구 (hermes 먼저) |
| [agent-bridge](silent-tray/agent-bridge/README.md) | 여러 CLI 에이전트를 OpenAI 호환 HTTP로 묶는 중계기. Hermes provider `custom:agent-bridge`로 Junie·Kilo·Freebuff를 Hermes 모델로 연결. 채팅방 층: slack·discord·agentpeerchat·reason·[telegram](silent-tray/agent-bridge/telegram/README.md)(Oracle 폴링) |
| [reverse-api-engineer](reverse-api-engineer/README.md) | API 없는 웹사이트를 탐색해 API 클라이언트 코드를 생성. 설정·래퍼만 저장소에 두고 데이터는 저장소 밖 `~/.reverse-api` 사용 |

## 2. Slack 브리지

- `slack-history.ps1` — Slack 채널 기록 조회 스크립트

## 3. 원격·인프라·보안

| 도구 | 설명 |
| --- | --- |
| [remote-mcp](silent-tray/remote-mcp/README.md) | 허용된 액션만 HTTPS로 원격 실행하는 경량 브리지 서버. MCP 세션 도구로 Pickle 및 agent-bridge 에이전트들과 half-duplex 대화도 제공 |
| [cron-watch](cron-watch/README.md) | Ubuntu 상시 장비용 `cron` 기반 HTTP 생존·디스크·메모리·SSL 만료 감시 |
| [control-chat-ui](silent-tray/control-chat-ui/README.md) | Windows 데스크톱 채팅 앱(`Pickle`·`Muse`·`ChatGPT`·`Claude` 등) 공통 UI 자동화 MCP 서버 (`backends/` × `profiles/`) |
| [bw-session](bw-session/README.md) | Bitwarden CLI 볼트 세션 유지 및 공용 비밀 조회 |
| [ddns](ddns/README.md) | DDNS 기록 관리 스크립트 |
| [ssh-key-backup](ssh-key-backup/README.md) | SSH 개인키 Vaultwarden 백업 |
| [decrypt-log](decrypt-log/README.md) | 셋업 실패 로그 묶음 NAS 복호화 |
| [quick-tunnel](quick-tunnel/README.md) | 로컬 폴더·포트·웹훅 수신을 무작위 trycloudflare 주소로 잠깐 개방 |

## 4. 저장소·문서·앱

| 도구 | 설명 |
| --- | --- |
| [silent-update-repository](silent-update-repository/README.md) | 로컬 변경과 충돌 없이 `origin/main`으로 최신화 |
| [doctor](doctor/README.md) | 저장소 문서·구조 규칙 어긋남 읽기 전용 검사 |
| [silent-tray](silent-tray/README.md) | 백그라운드 서비스 상태를 작업 표시줄 트레이로 표시 |
| [youtube](silent-tray/youtube/README.md) | 유튜브 탭 싱글톤 재생·일시정지와 광고 스킵 감시 공용 모듈 |
| [m11](m11/README.md) | Mdir III 감성 터미널 파일 관리자 |
| [m11-opentui](m11-opentui/README.md) | Mdir III 감성 듀얼 패널 OpenTUI PoC (Bun + TypeScript) |
| [bank-statement-ocr](bank-statement-ocr/README.md) | 은행 거래내역 스캔 로컬 OCR → 엑셀 변환 |
| [gmail-ci-cleanup](gmail-ci-cleanup/README.md) | Gmail 오래된 CI 실패 알림·스팸 피싱 메일 정리와 광고·소식 메일 자동 수신거부 Apps Script |
| [silent-log](silent-log/README.md) | bash·PowerShell·Python 공통 로그 라이브러리 |
| [codyssey](codyssey/README.md) | Codyssey 도구·문서 모음 (cli · proxy · docs) |
| [agent-lounge](agent-lounge/README.md) | 공개 AI 에이전트 라운지 MVP 뼈대 (`Supabase` · `Vercel` · `Figma` · `Lovable` 통합 테스트) |
| [hermes-headless](hermes-headless/README.md) | 세션 0 Hermes 실행 후 잔여 게이트웨이 정리 래퍼 |
| [safe-delete](safe-delete/README.md) | 예약 작업 삭제 전 XML 백업 검증 래퍼 (백업 실패 시 삭제 중단) |
| [diff-html](diff-html/README.md) | `git diff`(신규 파일 포함)를 폰용 색상 HTML로 생성, 수정 보고 첨부용 |
| [gen-llms-txt](gen-llms-txt/README.md) | 루트 `llms.txt` 목차 자동 생성·최신성 검사(`--check`) |
| [list-skills](list-skills/README.md) | `.agents/skills` 스킬을 출처(`external`·`adapted`·`custom`)별로 조회하고 스킬 README 생성·검사 |
