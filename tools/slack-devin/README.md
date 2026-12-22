# slack-devin

Devin CLI(`devin`)를 Slack Socket Mode 봇으로 연결하는 브리지입니다.

## 동작 방식

- Slack 멘션(`@Devin_Bot`)과 DM 메시지에만 반응합니다(무멘션 일반 메시지는 무시).
- 프롬프트를 임시 UTF-8 파일로 저장한 뒤 `devin -p --prompt-file <file> --respect-workspace-trust false`로 실행해 Windows 줄바꿈·한글·따옴표 깨짐을 피합니다.
- 스레드별 순차 큐와 watchdog 타임아웃(`DEVIN_TIMEOUT_SEC`, 기본 300초)을 둡니다.
- 발신자 허용 목록은 `AGENT_SLACK_ALLOWED_CHANNEL` 기준으로 fail-closed 처리합니다.

## 환경 변수

| 변수 | 기본값 | 설명 |
| --- | --- | --- |
| `DEVIN_SLACK_BOT_TOKEN` | (필수) | Slack Bot User OAuth Token (`xoxb-...`) |
| `DEVIN_SLACK_APP_TOKEN` | (필수) | Slack App-Level Token (`xapp-...`, `connections:write`) |
| `AGENT_SLACK_ALLOWED_CHANNEL` | (필수*) | `auto` 또는 채널 ID 목록 (`DEVIN_SLACK_ALLOWED_USERS` 미지정 시 필수) |
| `DEVIN_SLACK_ALLOWED_USERS` | - | 허용 사용자 ID 쉼표 구분(지정 시 우선) |
| `DEVIN_BIN` | `devin` | Devin CLI 실행 파일 경로 |
| `DEVIN_WORKDIR` | 저장소 루트 | Devin CLI 작업 디렉터리 |
| `DEVIN_MODEL` | - | `--model` 전달값 |
| `DEVIN_PERMISSION_MODE` | `normal` | `--permission-mode` 전달값 (`normal`, `accept-edits`, `smart`, `dangerous`) |
| `DEVIN_RESPECT_WORKSPACE_TRUST` | `false` | `--respect-workspace-trust` 값 |
| `DEVIN_CLOUD` | `false` | `true`면 `--cloud` 추가 |
| `DEVIN_TIMEOUT_SEC` | `300` | 단건 실행 타임아웃(초) |

## 실행 및 테스트

```powershell
# 단위 테스트
node --test tools/slack-devin/bridge.test.mjs

# 브리지 기동 (환경변수 -> Bitwarden bw-session -> 루트 .env 순서로 토큰 조회)
pwsh -NoProfile -File tools/slack-devin/run.ps1
```
