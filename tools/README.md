# tools

장비 셋업과 별개로 쓰는 도구 모음이다. 각 도구의 실행법은 폴더 안 `README.md`를 보며, 사람도 긴 명령을 외우지 않고 실행할 수 있도록 원샷 실행 래퍼(`run.bat` / `run.sh` 등)를 두는 것을 표준으로 한다(아직 래퍼가 없는 기존 도구는 증분 적용). (규칙 정본: [`.silent/rules/coding-and-logging.md`](../.silent/rules/coding-and-logging.md) §7~§9)

## 명명 규칙

- **평면 레이아웃 고정**: 도구는 `tools/<name>/` 평면에 두고, 도메인 하위 폴더(`tools/agent/<name>`)는 만들지 않는다. 도메인은 이름 접두사로만 표현한다.
- 소문자 kebab-case만 쓴다. 앱 내부 모듈(`silent-hub/<module>`)은 도구로 승격하지 않고 모듈로만 문서화한다.

| 형태 | 규칙 | 현재 도구 |
| --- | --- | --- |
| 도메인 접두사 (닫힌 목록) | `agent-` 에이전트 실행·세션·자동화 · `ops-` 상시 장비·네트워크·보안·감시(예약, 현재 도구 없음) · `repo-` 저장소 문서·검사·생성·갱신 · `channel-` Discord/Slack 운영 · `log-` 로그(예약, 현재 도구 없음) | `agent-auto-resume`, `agent-headless`, `agent-sessions`, `agent-lounge`, `repo-doctor`, `repo-update`, `channel-ops` |
| 단발 동작 도구 | `<verb>-<object>` 허용 | `diff-html`, `gen-llms-txt`, `list-skills` |
| 독립 앱·외부 래퍼 | 제품·업스트림 고유명 유지 | `m11`, `m11-opentui`, `silent-hub`, `silent-log`, `message-format`, `codyssey`, `bank-statement-ocr`, `gmail-ci-cleanup`, `reverse-api-engineer`, `headless-duckapi`, `happy`, `wyoming-moonshine-ko` |
| 공용 라이브러리 | 장비·도구 스크립트가 `source`/dot-source하는 공용 헬퍼 폴더. 도구가 아니라 라이브러리라 개명·도구 분류 대상에서 제외 | `claude-hooks`, `shared` |

- **동결 예외(legacy, 개명 금지)**: 참조가 많거나 장비 런타임·외부 명칭에 묶인 이름은 그대로 둔다 — `silent-log`, `silent-hub`, `bw-session`, `fluent-korean`, `m11`, `m11-opentui`, `diff-html`, `list-skills`, `gen-llms-txt`, `cron-watch`, `reverse-api-engineer`, `codyssey`, `decrypt-log`, `channel-ops`, `headless-duckapi`, `happy`, `agent-auto-resume`, `agent-sessions`, `agent-lounge`, `bank-statement-ocr`, `gmail-ci-cleanup`, `wyoming-moonshine-ko`, `migrate-tools-layout`, `quick-tunnel`, `ddns`, `claude-switch`.
- **개명 보류(계획)**: 위 동결 예외 중 `ddns`·`quick-tunnel`·`claude-switch`·`cron-watch`는 각각 `ops-ddns`·`ops-quick-tunnel`·`agent-claude-switch`·`ops-cron-watch`로의 개명 검토 대상이다. 저장소 밖 장비 설정·런타임 경로(작업 스케줄러, 우분투 crontab, 장비 로컬 `agent-bridge/config.json` 등)까지 함께 바뀌어야 하므로 별도 작업으로 진행하고, 그때까지는 현재 이름을 유지한다. `tools/` 폴더별 파일 성격 정리(`tests/`·`config/` 등 하위 폴더화)는 [`TODO.md`](../TODO.md)의 열린 항목이며, 일회용 이전 도구 `migrate-tools-layout`이 그 이전을 돕는다.

**상태 표기**: `m11-opentui` — PoC(확장자색·표시형식 정본) · `wyoming-moonshine-ko` — 시험(trial) · `agent-lounge` — MVP 테스트(미사용 시 삭제).

```mermaid
flowchart LR
    T[tools/] --> A[에이전트·자동화<br/>agent-auto-resume · agent-headless · agent-sessions · agent-lounge<br/>claude-switch · happy · channel-ops · fluent-korean<br/>reverse-api-engineer]
    T --> I[원격·인프라·보안<br/>bw-session · ddns · decrypt-log · quick-tunnel<br/>cron-watch · headless-duckapi · wyoming-moonshine-ko]
    T --> D[저장소·문서·앱<br/>repo-doctor · repo-update · silent-log · message-format · silent-hub<br/>diff-html · gen-llms-txt · list-skills · migrate-tools-layout<br/>m11 · m11-opentui · codyssey · bank-statement-ocr · gmail-ci-cleanup]
    T --> S[공용 라이브러리<br/>shared · claude-hooks]
```

## 1. 에이전트·자동화

| 도구 | 설명 |
| --- | --- |
| [agent-auto-resume](agent-auto-resume/README.md) | 무료 한도 초기화·예약 시각에 맞춰 대기 중인 에이전트 작업을 깨워 재개 |
| [agent-headless](agent-headless/README.md) | 세션 0 예약 작업으로 CLI 에이전트 등록(`register-agent-task.ps1`)·백업 검증 삭제(`remove-scheduled-task.ps1`)·세션 0 Hermes 래퍼(`run-hermes-headless.ps1`)를 제공 |
| [agent-sessions](agent-sessions/README.md) | 에이전트별 세션 위치를 찾아 목록·내용을 읽는 도구 (hermes 먼저) |
| [agent-lounge](agent-lounge/README.md) | 공개 AI 에이전트 라운지 MVP 뼈대 (`Supabase` · `Vercel` · `Figma` · `Lovable` 통합 테스트). **상태:** MVP 테스트 |
| [claude-switch](claude-switch/README.md) | `~/.claude` 설정은 공유하고 환경변수만 `FreeLLMAPI` ↔ `Codyssey` ↔ `Aclide` ↔ Default(원본)로 전환 |
| [channel-ops](channel-ops/README.md) | Discord 채널 백업·아카이브(삭제 없음)·새 채널 생성, 기본 드라이런 |
| [fluent-korean](fluent-korean/README.md) | 에이전트별 전역 지침 파일에 완전한 한국어 문장 지침 블록을 넣고 빼는 도구 |
| [happy](happy/README.md) | Happy CLI 데몬을 백그라운드로 실행 |
| [reverse-api-engineer](reverse-api-engineer/README.md) | API 없는 웹사이트를 탐색해 API 클라이언트 코드를 생성. 설정·래퍼만 저장소에 두고 데이터는 저장소 밖 `~/.reverse-api` 사용. 오프라인 HAR 분석(`analyze_har.py`, OWASP CRS·gitleaks 룰 위임) 포함 |

## 2. Slack 브리지

Slack 브리지는 최상위 도구가 아니라 `silent-hub`의 `agent-bridge/slack` 모듈이다. 폴더는 `tools/silent-hub/agent-bridge/slack/`이며 브리지(`bridge.mjs`, `run.ps1`)와 채널 기록 조회 헬퍼 [`slack-history.ps1`](silent-hub/agent-bridge/slack/slack-history.ps1)가 함께 있다.

- `slack-history.ps1` — Slack 채널·스레드 기록 조회 스크립트(`Get-SlackHistory`). `bw-session/Get-SilentSecret.ps1`을 dot-source해 `CLINE_SLACK_BOT_TOKEN`을 읽는다. 예전 최상위 `slack-history.ps1`은 이 폴더로 이동했다.

## 3. `silent-hub` 모듈

`tools/silent-hub/` 앱 내부의 모듈로, 최상위 도구가 아니다.

| 모듈 | 설명 |
| --- | --- |
| [agent-bridge](silent-hub/agent-bridge/README.md) | 여러 CLI 에이전트를 OpenAI 호환 HTTP로 묶는 중계기. Hermes provider `custom:agent-bridge`로 Junie·Kilo·Freebuff를 Hermes 모델로 연결. 채팅방 층: slack·discord·agentpeerchat·reason·[telegram](silent-hub/agent-bridge/telegram/README.md)(Oracle 폴링) |
| [remote-mcp](silent-hub/remote-mcp/README.md) | 허용된 액션만 HTTPS로 원격 실행하는 경량 브리지 서버. MCP 세션 도구로 Pickle 및 agent-bridge 에이전트들과 half-duplex 대화도 제공 |
| [control-chat-ui](silent-hub/control-chat-ui/README.md) | Windows 데스크톱 채팅 앱(`Pickle`·`Muse`·`ChatGPT`·`Claude` 등) 공통 UI 자동화 MCP 서버 (`backends/` × `profiles/`) |
| [youtube](silent-hub/youtube/README.md) | 유튜브 위젯 싱글톤 재생·일시정지와 광고 스킵 감시 공용 모듈 |
| [home-assistant](silent-hub/home-assistant/README.md) | Home Assistant 대시보드를 세로 폰 해상도 Chrome 앱 창(기본 390×844) 위젯으로 열기 |
| [platform-windows](silent-hub/platform-windows/README.md) | Windows 트레이 전용 구현(`tray-status.ps1`)과 웹 위젯 창 공용 실행기(`open-web-widget.ps1`) |
| [scrcpy](silent-hub/scrcpy/README.md) | 안드로이드 폰 화면을 PC 창에 띄워 마우스·키보드로 제어(무선 디버깅·USB 연결) |
| [web](silent-hub/web/README.md) | 모니터 서버가 서빙하는 TUI 웹 페이지(`page.html`·`page_*.js`·`tui_page.py`) |

## 4. 원격·인프라·보안

| 도구 | 설명 |
| --- | --- |
| [bw-session](bw-session/README.md) | Bitwarden CLI 볼트 세션 유지 및 공용 비밀 조회. `backup-ssh-keys.ps1`로 SSH 개인키 Vaultwarden 백업 |
| [cron-watch](cron-watch/README.md) | Ubuntu 상시 장비용 `cron` 기반 HTTP 생존·디스크·메모리·SSL 만료 감시 |
| [ddns](ddns/README.md) | DDNS 기록 관리 스크립트 |
| [decrypt-log](decrypt-log/README.md) | 셋업 실패 로그 묶음 NAS 복호화 |
| [quick-tunnel](quick-tunnel/README.md) | 로컬 폴더·포트·웹훅 수신을 무작위 trycloudflare 주소로 잠깐 개방 |
| [headless-duckapi](headless-duckapi/README.md) | duck.ai 호환 헤드리스 API 서버 (vendored) |
| [wyoming-moonshine-ko](wyoming-moonshine-ko/README.md) | Moonshine tiny-ko 한국어 STT의 HA Wyoming 시험 서버. **상태:** 시험(trial) |

## 5. 저장소·문서·앱

| 도구 | 설명 |
| --- | --- |
| [repo-doctor](repo-doctor/README.md) | 저장소 문서·구조 규칙 어긋남 검사(`doctor.py`)·환경변수 프리플라이트(`--env`, `--check-env-example`)와 셋업 모듈 SKIP 판정 감사(`skip_audit.py`) |
| [repo-update](repo-update/README.md) | 로컬 변경과 충돌 없이 `origin/main`으로 최신화 |
| [silent-hub](silent-hub/README.md) | 백그라운드 서비스 상태를 작업 표시줄 트레이로 표시 |
| [silent-log](silent-log/README.md) | bash·PowerShell·Python·배치 공통 로그 라이브러리 |
| [message-format](message-format/README.md) | 외부 메시지의 발신 접두사(`[Pickle] `)·오류·오프라인 포맷·분할·절단 공용 라이브러리 (`message_format.py`)와 발신 양식 검사기 (`check_outbound_format.py`) |
| [diff-html](diff-html/README.md) | `git diff`(신규 파일 포함)를 폰용 색상 HTML로 생성, 수정 보고 첨부용 |
| [gen-llms-txt](gen-llms-txt/README.md) | 루트 `llms.txt` 목차 자동 생성·최신성 검사(`--check`) |
| [list-skills](list-skills/README.md) | `.agents/skills` 스킬을 출처(`external`·`adapted`·`custom`)별로 조회하고 스킬 README 생성·검사 |
| [migrate-tools-layout](migrate-tools-layout/README.md) | 일회용 `tools/*` 레이아웃 이전 도구 |
| [m11](m11/README.md) | Mdir III 감성 터미널 파일 관리자 |
| [m11-opentui](m11-opentui/README.md) | Mdir III 감성 듀얼 패널 OpenTUI PoC (Bun + TypeScript). **상태:** PoC · `silent-hub` M11 탭의 확장자색·표시형식(`src/theme.ts`, `src/config.ts`, `src/fs.ts`) 정본 (UI 테마 자체는 `silent-hub` `core.THEMES` 정본) |
| [bank-statement-ocr](bank-statement-ocr/README.md) | 은행 거래내역 스캔 로컬 OCR → 엑셀 변환 |
| [gmail-ci-cleanup](gmail-ci-cleanup/README.md) | Gmail 오래된 CI 실패 알림·스팸 피싱 메일 정리와 광고·소식 메일 자동 수신거부 Apps Script |
| [codyssey](codyssey/README.md) | Codyssey 도구·문서 모음 (cli · proxy · docs) |

## 6. 공용 라이브러리

장비 셋업 스크립트와 `tools/` 도구가 함께 쓰는 라이브러리다(원래 `devices/_shared/`에 있던 공용 라이브러리·훅을 옮김).

| 폴더 | 설명 |
| --- | --- |
| [claude-hooks](claude-hooks/README.md) | Claude Code PreToolUse 가드 훅(`claude-guard.py`·`silent_log.py`) |
| [shared](shared/README.md) | Windows 공용 `lib-*.ps1` 6종·`run_modules.sh`·`mingit-version.txt` |
