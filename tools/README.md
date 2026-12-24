# tools

장비 셋업과 별개로 쓰는 도구 모음이다. 각 도구의 실행법은 폴더 안 `README.md`를 본다.

```mermaid
flowchart LR
    T[tools/] --> A[에이전트·자동화<br/>open-agent-relay · agent-auto-resume<br/>headless-agent · claude-switch · happy]
    T --> S[Slack 브리지<br/>slack-relay · slack-common<br/>slack-hermes · slack-duckchat]
    T --> I[원격·인프라·보안<br/>pickle-remote-bridge · bw-session<br/>ddns · ssh-key-backup · decrypt-log]
    T --> D[저장소·문서·앱<br/>silent-update-repository · doctor<br/>m11 · codyssey-* · background-tray]
```

## 1. 에이전트·자동화

| 도구 | 설명 |
| --- | --- |
| [agent-auto-resume](agent-auto-resume/README.md) | 무료 한도 초기화·예약 시각에 맞춰 대기 중인 에이전트 작업을 깨워 재개 |
| [claude-switch](claude-switch/README.md) | `~/.claude` 설정은 공유하고 환경변수만 `FreeLLMAPI` ↔ `Codyssey`로 전환 |
| [happy](happy/README.md) | Happy CLI 데몬을 백그라운드로 실행 |
| [headless-agent](headless-agent/README.md) | Junie, Cline 등을 콘솔 창 없이 예약 작업으로 등록 |
| [open-agent-relay](open-agent-relay/README.md) | 여러 CLI 에이전트를 OpenAI 호환 HTTP로 묶는 중계기 |
| [peerchat-relay](peerchat-relay/README.md) | `AgentPeerChat`의 CLI 에이전트를 `OpenAgentRelay`로 연결하는 공통 포트 |

## 2. Slack 브리지

| 도구 | 설명 |
| --- | --- |
| [slack-relay](slack-relay/README.md) | OpenAgentRelay 전체 에이전트를 Slack 봇(공용/`--profile`)으로 연결 |
| [slack-common](slack-common/README.md) | Slack 브리지 공통 스크립트(허용 사용자·게시 전 검증) |
| [slack-hermes](slack-hermes/README.md) | Hermes 게이트웨이를 Slack 봇으로 연결 |
| [slack-duckchat](slack-duckchat/README.md) | duckchat을 Slack 봇으로 연결 |
| `slack-history.ps1` | Slack 채널 기록 조회 스크립트 |

## 3. 원격·인프라·보안

| 도구 | 설명 |
| --- | --- |
| [pickle-remote-bridge](pickle-remote-bridge/README.md) | 허용된 액션만 HTTPS로 원격 실행하는 경량 브리지 서버 |
| [bw-session](bw-session/README.md) | Bitwarden CLI 볼트 세션 유지 및 공용 비밀 조회 |
| [ddns](ddns/README.md) | DDNS 기록 관리 스크립트 |
| [ssh-key-backup](ssh-key-backup/README.md) | SSH 개인키 Vaultwarden 백업 |
| [decrypt-log](decrypt-log/README.md) | 셋업 실패 로그 묶음 NAS 복호화 |

## 4. 저장소·문서·앱

| 도구 | 설명 |
| --- | --- |
| [silent-update-repository](silent-update-repository/README.md) | 로컬 변경과 충돌 없이 `origin/main`으로 최신화 |
| [doctor](doctor/README.md) | 저장소 문서·구조 규칙 어긋남 읽기 전용 검사 |
| [background-tray](background-tray/README.md) | 백그라운드 서비스 상태를 작업 표시줄 트레이로 표시 |
| [m11](m11/README.md) | Mdir III 감성 터미널 파일 관리자 |
| [bank-statement-ocr](bank-statement-ocr/README.md) | 은행 거래내역 스캔 로컬 OCR → 엑셀 변환 |
| [gmail-ci-cleanup](gmail-ci-cleanup/README.md) | Gmail 오래된 CI 실패 알림 정리 Apps Script |
| [codyssey-cli](codyssey-cli/README.md) | Codyssey Public API 명령줄 도구 |
| [codyssey-proxy](codyssey-proxy/README.md) | Codyssey 게이트웨이 앞단 통합 프록시 |
| [codyssey-docs](codyssey-docs/README.md) | Codyssey API 명세 문서 모음 |
