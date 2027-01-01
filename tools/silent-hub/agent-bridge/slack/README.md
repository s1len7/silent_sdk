# slack-relay

`agent-bridge`를 Slack Socket Mode 봇으로 연결하는 통합 브리지입니다.
개별 에이전트마다 `slack-<에이전트>` 브리지를 복제하지 않고, 기본 봇
`@Relay`의 `/<모델명> <질문>`으로 `agent-bridge`에 등록된 모든
CLI·HTTP 에이전트를 호출합니다.

2026-12-27에 Slack 앱을 `Relay`와 `Hermes`만 남기고 정리했습니다.
`Muse`·`Pickle`·`Cline`·`DuckChat` 전용 봇 앱은 삭제됐으므로 전용
프로필(`--profile cline` 등)은 가동하지 않으며, 삭제된 봇을 되살리지
않습니다. 프로필 코드와 래퍼(`run-<이름>-bridge.ps1`)는 남아 있으나
토큰이 없어 동작하지 않습니다. CLI 에이전트 자체는 그대로이며
`@Relay /<모델명>`으로 호출합니다.
Hermes는 Relay 모델로 등록돼 `@Relay /hermes <질문>`으로 호출할 수 있고,
전용 봇 `@Hermes_Bot` 멘션은 Hermes gateway가 받습니다. Hermes 전용
프로필(`--profile hermes`)은 가동하지 않습니다.

```text
Slack (#main-hub)
  └─ @Relay /models             ──► GET  /v1/models
  └─ @Relay /cline 질문         ──► POST /v1/runs { model: "cline" } (ACP)
  └─ @Relay 기본 질문           ──► POST /v1/chat/completions { model: RELAY_DEFAULT_MODEL }
```

답글은 멘션 스레드에 달립니다. 채널 본문에는 멘션만 보이고 답글 수
표시만 붙으므로, 무응답으로 보이면 스레드를 먼저 확인하십시오. Cline은
`acp_command`로 ACP 모드에서 실행되며, 브리지는 `/v1/runs`의 완료를 폴링합니다.

## 채널 기록 조회 (`slack-history.ps1`)

같은 폴더의 `slack-history.ps1`을 dot-source하면 `Get-SlackHistory -Channel <ID> [-ThreadTs <ts>] [-Limit N]`로 최근 채널·스레드 기록을 조회할 수 있습니다. 토큰은 `run.ps1`과 같은 순서(환경 변수 → `bw-session` → 저장소 루트 `.env`)로 `CLINE_SLACK_BOT_TOKEN`을 읽습니다.

> 현재 `CLINE_SLACK_BOT_TOKEN`은 Cline 봇 앱 삭제(2026-12-27)로 무효라 그대로는 동작하지 않습니다. 사용하려면 해당 채널에 접근 권한이 있는 유효한 봇 토큰을 `CLINE_SLACK_BOT_TOKEN` 이름으로 공급해야 합니다(스크립트가 읽는 토큰 이름은 이것 하나뿐).

## 환경 변수

시크릿은 `run.ps1`이 환경 변수 → Bitwarden(`bw-session`) → 저장소 루트
`.env` 순서로 조회합니다. 볼트 항목 이름이 곧 변수 이름입니다.

| 변수 | 기본값 | 설명 |
| --- | --- | --- |
| `RELAY_SLACK_BOT_TOKEN` | (필수) | 기본 봇 Slack Bot User OAuth Token (`xoxb-...`) |
| `RELAY_SLACK_APP_TOKEN` | (필수) | 기본 봇 Slack App-Level Token (`xapp-...`, `connections:write`) |
| `CLINE_SLACK_BOT_TOKEN` | - | Cline 전용 봇 토큰. 앱 삭제로 무효 (2026-12-27) |
| `CLINE_SLACK_APP_TOKEN` | - | Cline 전용 봇 앱 토큰. 앱 삭제로 무효 (2026-12-27) |
| `JUNIE_SLACK_BOT_TOKEN` / `JUNIE_SLACK_APP_TOKEN` | (junie 프로필 필수) | Junie 전용 봇 토큰 (미발급) |
| `FREEBUFF_SLACK_BOT_TOKEN` / `FREEBUFF_SLACK_APP_TOKEN` | (freebuff 프로필 필수) | Freebuff 전용 봇 토큰 (미발급) |
| `OPENCODE_SLACK_BOT_TOKEN` / `OPENCODE_SLACK_APP_TOKEN` | (opencode 프로필 필수) | OpenCode 전용 봇 토큰 (미발급, Relay 모델 미등록) |
| `PICKLE_SLACK_BOT_TOKEN` / `PICKLE_SLACK_APP_TOKEN` | (pickle 프로필 필수) | Pickle 전용 봇 토큰 (미발급, 로컬 백엔드 없음) |
| `OPEN_AGENT_RELAY_URL` | `tools/silent-hub/agent-bridge/config.json`의 `port`로 조립 | 예: `http://127.0.0.1:14674`. 지정하면 그 값을 우선 |
| `OPEN_AGENT_RELAY_TOKEN` | `tools/silent-hub/agent-bridge/config.json`의 `token` | `agent-bridge` Bearer 토큰. 지정하면 그 값을 우선 |
| `AGENT_SLACK_ALLOWED_CHANNEL` | (필수*) | `auto` 또는 채널 ID 목록 (`RELAY_SLACK_ALLOWED_USERS` 미지정 시 필수, 없으면 fail-closed) |
| `RELAY_SLACK_ALLOWED_USERS` | - | 허용 사용자 ID 쉼표 구분(지정 시 우선) |
| `RELAY_DEFAULT_MODEL` | - | 슬래시 모델명 없이 멘션할 때 사용할 기본 모델 (전용 프로필은 프로필 이름이 기본 모델) |
| `RELAY_PREFIX_MODEL` | `true` | 응답 앞에 `[모델명]` 표시 여부 (전용 프로필은 표시하지 않음) |
| `RELAY_TIMEOUT_SEC` | `300` | 요청 타임아웃(초) |
| `RELAY_PROFILES` | - | 다중 봇 모드 프로필 목록 (예: `relay,cline`). `--profiles` 인자가 우선 |
| `<프로필>_DEFAULT_MODEL` | 프로필 이름 | 전용 봇 기본 모델 (예: `CLINE_DEFAULT_MODEL`). 공통 `RELAY_DEFAULT_MODEL`은 기본 봇 전용 |
| `<프로필>_PREFIX_MODEL` | `false` | 전용 봇 응답 앞 `[모델명]` 표시 여부 |

## 실행 및 테스트

```powershell
# 단위 테스트
node --test tools/silent-hub/agent-bridge/slack/bridge.test.mjs

# 기본 봇 기동 (환경변수 -> Bitwarden bw-session -> 루트 .env 순서로 시크릿 조회)
powershell -NoProfile -ExecutionPolicy Bypass -File tools/silent-hub/agent-bridge/slack/run.ps1

```

상시 가동은 로그 래퍼를 예약 작업으로 띄웁니다. 래퍼는 저장소 루트에서
`run.ps1`을 실행하고 출력을 `tmp` 로그에 덧붙입니다.

| 봇 | 래퍼 | 로그 |
| --- | --- | --- |
| `@Relay` (기본) | `tools/silent-hub/agent-bridge/slack/run-profile-bridge.ps1 -BotProfile relay` | `tmp/slack-relay-bridge.log` |
| ~~`@Cline_Bot`~~ (앱 삭제, 가동 금지) | `tools/silent-hub/agent-bridge/slack/run-profile-bridge.ps1 -BotProfile cline` | - |
| Junie 전용 (junie 프로필, 토큰 미발급) | `tools/silent-hub/agent-bridge/slack/run-profile-bridge.ps1 -BotProfile junie` | `tmp/slack-relay-junie.log` |
| Freebuff 전용 (freebuff 프로필, 토큰 미발급) | `tools/silent-hub/agent-bridge/slack/run-profile-bridge.ps1 -BotProfile freebuff` | `tmp/slack-relay-freebuff.log` |
| OpenCode 전용 (opencode 프로필, 토큰 미발급·Relay 모델 미등록) | `tools/silent-hub/agent-bridge/slack/run-profile-bridge.ps1 -BotProfile opencode` | `tmp/slack-relay-opencode.log` |
| Pickle 전용 (pickle 프로필, 토큰 미발급·로컬 백엔드 없음) | `tools/silent-hub/agent-bridge/slack/run-profile-bridge.ps1 -BotProfile pickle` | `tmp/slack-relay-pickle.log` |

## 재설치

재설치·복구 절차는 [messaging-ops `slack-ops` 참고 문서](../../../../.agents/skills/messaging-ops/references/slack-ops.md)에 있습니다.
