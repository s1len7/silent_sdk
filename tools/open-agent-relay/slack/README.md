# slack-relay

`OpenAgentRelay`를 Slack Socket Mode 봇으로 연결하는 통합 브리지입니다.
개별 에이전트마다 `slack-<에이전트>` 브리지를 복제하지 않고, 기본 봇
`@Relay`의 `/<모델명> <질문>`으로 `OpenAgentRelay`에 등록된 모든
CLI·HTTP 에이전트를 호출합니다. 전용 봇이 필요한 에이전트는 프로필로
붙입니다. 현재 가동 프로필은 Cline 전용 봇
`@Cline_Bot`(`--profile cline`, 기본 모델 `cline` 고정)입니다.
Junie·Freebuff·OpenCode·Pickle 전용 프로필도 코드상으로 추가돼
있으나(`run-<이름>-bridge.ps1`), Slack 봇 토큰 발급 전에는
가동하지 않습니다. Junie·Freebuff는 OpenAgentRelay에 모델이
등록·활성화돼 있고, OpenCode는 Relay 실제 설정에 아직 없으며,
Pickle은 로컬 실행 백엔드가 없어 프로필만 있는 상태입니다.
다중 봇 모드(`--profiles relay,cline`)에서는 한 프로세스가 여러 봇
토큰을 받아 프로필별로 라우팅합니다. 봇 이름과 기본 모델은 설정값
(`<프로필>_DEFAULT_MODEL` 등)으로 둡니다.
Hermes는 Relay 모델로 등록돼 `@Relay /hermes <질문>`으로 호출할 수 있습니다. 다만 `@Hermes_Bot` 전용 프로필(`--profile hermes`)은 가동하지 않으며, Slack 멘션은 기존 Hermes gateway가 받습니다. gateway를 유지하기로 했으므로 전용 프로필은 가동하지 않습니다.

```text
Slack (#main-hub)
  └─ @Relay /models             ──► GET  /v1/models
  └─ @Relay /cline 질문         ──► POST /v1/chat/completions { model: "cline" }
  └─ @Relay 기본 질문           ──► POST /v1/chat/completions { model: RELAY_DEFAULT_MODEL }
  └─ @Cline_Bot 질문            ──► POST /v1/chat/completions { model: "cline" }
```

답글은 멘션 스레드에 달립니다. 채널 본문에는 멘션만 보이고 답글 수
표시만 붙으므로, 무응답으로 보이면 스레드를 먼저 확인하십시오.

## 환경 변수

시크릿은 `run.ps1`이 환경 변수 → Bitwarden(`bw-session`) → 저장소 루트
`.env` 순서로 조회합니다. 볼트 항목 이름이 곧 변수 이름입니다.

| 변수 | 기본값 | 설명 |
| --- | --- | --- |
| `RELAY_SLACK_BOT_TOKEN` | (필수) | 기본 봇 Slack Bot User OAuth Token (`xoxb-...`) |
| `RELAY_SLACK_APP_TOKEN` | (필수) | 기본 봇 Slack App-Level Token (`xapp-...`, `connections:write`) |
| `CLINE_SLACK_BOT_TOKEN` | (cline 프로필 필수) | Cline 전용 봇 Bot User OAuth Token |
| `CLINE_SLACK_APP_TOKEN` | (cline 프로필 필수) | Cline 전용 봇 App-Level Token |
| `JUNIE_SLACK_BOT_TOKEN` / `JUNIE_SLACK_APP_TOKEN` | (junie 프로필 필수) | Junie 전용 봇 토큰 (미발급) |
| `FREEBUFF_SLACK_BOT_TOKEN` / `FREEBUFF_SLACK_APP_TOKEN` | (freebuff 프로필 필수) | Freebuff 전용 봇 토큰 (미발급) |
| `OPENCODE_SLACK_BOT_TOKEN` / `OPENCODE_SLACK_APP_TOKEN` | (opencode 프로필 필수) | OpenCode 전용 봇 토큰 (미발급, Relay 모델 미등록) |
| `PICKLE_SLACK_BOT_TOKEN` / `PICKLE_SLACK_APP_TOKEN` | (pickle 프로필 필수) | Pickle 전용 봇 토큰 (미발급, 로컬 백엔드 없음) |
| `OPEN_AGENT_RELAY_URL` | `tools/open-agent-relay/config.json`의 `port`로 조립 | 예: `http://127.0.0.1:14674`. 지정하면 그 값을 우선 |
| `OPEN_AGENT_RELAY_TOKEN` | `tools/open-agent-relay/config.json`의 `token` | `OpenAgentRelay` Bearer 토큰. 지정하면 그 값을 우선 |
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
node --test tools/open-agent-relay/slack/bridge.test.mjs

# 기본 봇 기동 (환경변수 -> Bitwarden bw-session -> 루트 .env 순서로 시크릿 조회)
powershell -NoProfile -ExecutionPolicy Bypass -File tools/open-agent-relay/slack/run.ps1

# Cline 전용 봇 기동
powershell -NoProfile -ExecutionPolicy Bypass -File tools/open-agent-relay/slack/run.ps1 -BotProfile cline

# 다중 봇 모드: 한 프로세스로 기본 봇과 Cline 전용 봇 동시 기동
powershell -NoProfile -ExecutionPolicy Bypass -File tools/open-agent-relay/slack/run.ps1 -BotProfiles 'relay,cline'
```

상시 가동은 로그 래퍼를 예약 작업으로 띄웁니다. 래퍼는 저장소 루트에서
`run.ps1`을 실행하고 출력을 `tmp` 로그에 덧붙입니다.

| 봇 | 래퍼 | 로그 |
| --- | --- | --- |
| `@Relay` (기본) | `tools/open-agent-relay/slack/run-relay-bridge.ps1` | `tmp/slack-relay-bridge.log` |
| `@Cline_Bot` (cline 프로필) | `tools/open-agent-relay/slack/run-cline-bridge.ps1` | `tmp/slack-relay-cline.log` |
| Junie 전용 (junie 프로필, 토큰 미발급) | `tools/open-agent-relay/slack/run-junie-bridge.ps1` | `tmp/slack-relay-junie.log` |
| Freebuff 전용 (freebuff 프로필, 토큰 미발급) | `tools/open-agent-relay/slack/run-freebuff-bridge.ps1` | `tmp/slack-relay-freebuff.log` |
| OpenCode 전용 (opencode 프로필, 토큰 미발급·Relay 모델 미등록) | `tools/open-agent-relay/slack/run-opencode-bridge.ps1` | `tmp/slack-relay-opencode.log` |
| Pickle 전용 (pickle 프로필, 토큰 미발급·로컬 백엔드 없음) | `tools/open-agent-relay/slack/run-pickle-bridge.ps1` | `tmp/slack-relay-pickle.log` |

## 재설치 절차

셋업 모듈 없이, 저장소 전체를 볼 수 있는 CLI 에이전트가 이 절만 보고
현재 상태와 동일하게 재현하기 위한 절차입니다. 저장소 경로는
`$HOME\silent_sdk`로 적습니다.

### 1. 전제 도구

- 저장소 클론, Node.js, Bitwarden CLI(`bw`)와 Vaultwarden 로그인,
  Cline CLI, Python 3.12. `devices/desktop/setup.ps1` 단계에 들어 있습니다.
- `bw-session`으로 볼트를 풀어 두십시오 (`tools/bw-session/README.md`).
  세션이 없으면 브리지가 토큰을 읽지 못합니다.
- 로그 폴더 `$HOME\silent_sdk\tmp`가 있어야 합니다 (`.gitkeep`으로 유지됨).

### 2. OpenAgentRelay 서버 설정

`tools/open-agent-relay/config.example.json`을
`tools/open-agent-relay/config.json`(gitignore 대상)으로 복사하고 다음을
맞추십시오. 토큰 값은 저장소에 넣지 않습니다.

- `host`: `127.0.0.1`, `port`: `14674` 고정
  (트레이 감시 `tools/background-tray/tray-config.json`의 포트와 일치)
- `token`: 임의로 생성해 이 파일에만 둡니다. 브리지는 `run.ps1`이
  이 파일에서 토큰과 URL을 읽으므로 볼트에 따로 넣지 않아도 됩니다.
- `models`: `junie`, `kilo`, `freebuff`, `cline`, `hermes` 다섯 개를
  `enabled: true`로 켭니다. `cline` 명령 경로
  (`$HOME\AppData\Roaming\npm\node_modules\cline\bin\cline`)가 실제
  설치 위치와 같은지 확인하십시오.

### 3. 토큰과 허용 채널

볼트에 다음 항목 이름으로 토큰을 넣으십시오. 같은 장비 재설치면 기존
항목이 그대로 살아 있습니다.

- `RELAY_SLACK_BOT_TOKEN`, `RELAY_SLACK_APP_TOKEN`
- `CLINE_SLACK_BOT_TOKEN`, `CLINE_SLACK_APP_TOKEN`

저장소 루트 `.env`에는 `AGENT_SLACK_ALLOWED_CHANNEL=auto`를 둡니다
(`.env.example` 참고). 없으면 브리지가 fail-closed로 종료합니다.

Slack 앱 자체(Socket Mode 켜기, 스코프, 채널 초대)는 저장소 밖
설정입니다. 앱을 새로 만들어야 하는 상황은 이 절차로 해결되지 않으며,
새 토큰을 발급해 위 볼트 항목을 교체해야 합니다.

### 4. 예약 작업 3개

모두 로그온 트리거, 현재 사용자 Interactive/Limited, 창 없이
`conhost.exe --headless`로 띄웁니다.

| 작업 이름 | 액션 | 작업 폴더 |
| --- | --- | --- |
| `Open Agent Relay` | `pythonw.exe "$HOME\silent_sdk\tools\open-agent-relay\middleware.py" --config "$HOME\silent_sdk\tools\open-agent-relay\config.json"` | `$HOME\silent_sdk\tools\open-agent-relay` |
| `Slack Relay Bridge` | `conhost.exe --headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$HOME\silent_sdk\tools\open-agent-relay\slack\run-relay-bridge.ps1"` | `$HOME\silent_sdk` |
| `Slack Relay Cline Bridge` | `conhost.exe --headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$HOME\silent_sdk\tools\open-agent-relay\slack\run-cline-bridge.ps1"` | `$HOME\silent_sdk` |

설정값은 세 작업 모두 다음으로 맞춥니다. 기본값으로 만들면 실행 시간
제한 72시간이 걸려 브리지가 3일 뒤 조용히 죽습니다.

- `RestartCount` 3, `RestartInterval` 1분
- `MultipleInstances` IgnoreNew
- `ExecutionTimeLimit` 무제한 (`PT0S`)

참고로 현재 desktop의 `Open Agent Relay` 작업은 재시작 0회,
`ExecutionTimeLimit` 72시간(`PT72H`)으로 위 값과 다릅니다. 재설치 때는
위 값으로 맞추십시오.

트레이 감시는 `tools/background-tray/tray-config.json`에 이미 들어
있습니다. 작업 이름이 위 표와 같으면 그대로 감시됩니다.

### 5. 검증

1. 예약 작업 3개가 모두 Running인지 확인합니다.
2. `node` 프로세스가 정확히 2개인지 확인합니다. 기본 봇 1개
   (`bridge.mjs`, `--profile` 없음)와 cline 프로필 1개
   (`bridge.mjs --profile cline`)입니다. 중복이면 옛 프로세스를 먼저
   종료하십시오.
3. 로그 두 개(`tmp/slack-relay-bridge.log`, `tmp/slack-relay-cline.log`)에
   `Socket Mode connected`가 찍혔는지 확인합니다.
4. `config.json`의 토큰으로 `Authorization: Bearer <토큰>` 헤더를 붙여
   `GET http://127.0.0.1:14674/v1/models`를 호출했을 때 `cline`,
   `freebuff`, `junie`, `kilo` 네 개가 나오는지 확인합니다.
   토큰 없이 호출하면 401이 정상입니다.
5. `#main-hub`에서 `@Relay /models`와 `@Cline_Bot` 인사를 멘션해
   스레드 답글이 각각 한 개씩 오는지 확인합니다.
