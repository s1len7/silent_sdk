# Slack DuckChat

`duckduckgo-chat-cli`(`duckchat`)를 Slack Socket Mode로 연결해 `@DuckChat` 봇으로 질의·요약·2차 의견을 받기 위한 브리지입니다.

## 사전 준비

1. Chrome 또는 Chromium 115+ 설치
2. `duckduckgo-chat-cli` 최신 릴리스 바이너리를 받아 PATH에 등록 (또는 `DUCKCHAT_BIN`으로 경로 지정)
3. **최초 1회 대화형 실행**으로 Duck.ai 약관 동의 완료 (`duckchat` 실행 후 동의)
4. Slack 앱(Socket Mode + `app_mentions:read`, `channels:history`, `groups:history`, `im:history`, `channels:read`, `groups:read`, `users:read`, `chat:write`) 생성 후 채널 초대(`/invite @DuckChat`)

## 설정

시크릿은 `Get-SilentSecret.ps1`을 통해 환경변수 -> Bitwarden(`bw-session`) -> 저장소 루트 `.env` 순서로 읽습니다. 값은 채팅이나 저장소에 적지 않습니다.

```text
DUCKCHAT_SLACK_BOT_TOKEN=xoxb-...
DUCKCHAT_SLACK_APP_TOKEN=xapp-...
AGENT_SLACK_ALLOWED_CHANNEL=auto
```

선택 설정:

- `DUCKCHAT_MODE`: `api`(기본값) 또는 `cli`
  - `api`: 로컬 HTTP API(`POST /api/v1/chat`) 호출. `duckchat` 안에서 `/api`를 켜 둔 상태여야 합니다.
  - `cli`: 매 요청마다 `duckchat --prompt - --json` 실행 (stdin 파이프 전달, 별도 `cmd.exe` 따옴표 우회 없음)
- `DUCKCHAT_API_URL`: 기본 `http://127.0.0.1:8080`
- `DUCKCHAT_API_KEY`: API 키 인증 사용 시 지정 (`X-API-Key` 헤더 전송)
- `DUCKCHAT_BIN`: `cli` 모드 실행 파일 경로 (기본 `duckchat`)
- `DUCKCHAT_MODEL`: 사용할 모델 ID (예: `gpt-6-luna`, `claude-haiku-4-5`)
- `DUCKCHAT_SLACK_ALLOWED_USERS`: A-rule 대신 명시 허용할 Slack 사용자 ID 목록(쉼표 구분)
- `DUCKCHAT_TIMEOUT_SEC`: 응답 대기 제한 초 (기본 `120`)

## 보안 규칙

- `AGENT_SLACK_ALLOWED_CHANNEL`이 비어 있거나 누락되면 **fail closed**로 즉시 중단합니다. (`DUCKCHAT_SLACK_ALLOWED_USERS` 명시 override 시 예외)
- 허용 발신자는 `is_bot` 또는 `is_owner`/`is_admin`만 통과합니다(A-rule).
- 채널에서는 멘션(`@DuckChat`)만 응답하고, DM은 허용합니다.

## 실행 및 테스트

```powershell
# Windows 실행
powershell -ExecutionPolicy Bypass -File tools\slack-duckchat\run.ps1

# 단위 테스트 (Node.js)
node --test tools/slack-duckchat/bridge.test.mjs
```

## 제약 사항

- 코딩 에이전트가 아니라 채팅 AI이므로 파일 수정·쉘 실행·저장소 작업은 수행하지 않습니다.
- Duck.ai 비공식 클라이언트여서 서비스 정책 변경이나 레이트리밋에 영향받을 수 있습니다.
- `ChatRequest.message` 10,000자 제한을 넘으면 오래된 채널/스레드 문맥부터 자동으로 잘라냅니다.
