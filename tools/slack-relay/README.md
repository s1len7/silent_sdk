# slack-relay

`OpenAgentRelay`를 Slack Socket Mode 봇 **1개**로 연결하는 통합 브리지입니다.
개별 에이전트마다 `slack-<에이전트>` 브리지를 복제하지 않고, `/<모델명> <질문>`으로
`OpenAgentRelay`에 등록된 모든 CLI·HTTP 에이전트를 호출합니다.

```text
Slack (#main-hub)
  └─ @Relay /models             ──► GET  /v1/models
  └─ @Relay /devin 질문         ──► POST /v1/chat/completions { model: "devin" }
  └─ @Relay /claude 질문        ──► POST /v1/chat/completions { model: "claude" }
  └─ @Relay 기본 질문           ──► POST /v1/chat/completions { model: RELAY_DEFAULT_MODEL }
```

## 환경 변수

| 변수 | 기본값 | 설명 |
| --- | --- | --- |
| `RELAY_SLACK_BOT_TOKEN` | (필수) | Slack Bot User OAuth Token (`xoxb-...`) |
| `RELAY_SLACK_APP_TOKEN` | (필수) | Slack App-Level Token (`xapp-...`, `connections:write`) |
| `OPEN_AGENT_RELAY_URL` | (필수) | 예: `http://127.0.0.1:8787` |
| `OPEN_AGENT_RELAY_TOKEN` | (필수) | `OpenAgentRelay` Bearer 토큰 |
| `AGENT_SLACK_ALLOWED_CHANNEL` | (필수*) | `auto` 또는 채널 ID 목록 (`RELAY_SLACK_ALLOWED_USERS` 미지정 시 필수) |
| `RELAY_SLACK_ALLOWED_USERS` | - | 허용 사용자 ID 쉼표 구분(지정 시 우선) |
| `RELAY_DEFAULT_MODEL` | - | 슬래시 모델명 없이 멘션할 때 사용할 기본 모델 |
| `RELAY_PREFIX_MODEL` | `true` | 응답 앞에 `[모델명]` 표시 여부 |
| `RELAY_TIMEOUT_SEC` | `300` | 요청 타임아웃(초) |

## 실행 및 테스트

```powershell
# 단위 테스트
node --test tools/slack-relay/bridge.test.mjs

# 브리지 기동 (환경변수 -> Bitwarden bw-session -> 루트 .env 순서로 시크릿 조회)
pwsh -NoProfile -File tools/slack-relay/run.ps1
```
