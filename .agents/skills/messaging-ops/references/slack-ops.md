# `slack-ops`

Slack 브리지(`tools/silent-hub/agent-bridge/slack/`, `@Relay`)를 셋업 모듈 없이 현재 상태와 동일하게 재설치·복구하는 절차다. 저장소 경로는 `<repo>`로 적는다. (비밀값 취급 기준: [verification-and-security.md §5](../../../../docs/agent/rules/verification-and-security.md#5-비밀값-로드-표준-및-단일-폴러-원칙))

## 1. 전제 도구

- 저장소 클론, Node.js, Bitwarden CLI(`bw`)와 Vaultwarden 로그인,
  Cline CLI, Python 3.12. `devices/desktop/setup.ps1` 단계에 들어 있습니다.
- `bw-session`으로 볼트를 풀어 두십시오 (`tools/bw-session/README.md`).
  세션이 없으면 브리지가 토큰을 읽지 못합니다.
- 로그 폴더 `<repo>\tmp`가 있어야 합니다 (`.gitkeep`으로 유지됨).

## 2. agent-bridge 서버 설정

`tools/silent-hub/agent-bridge/config.example.json`을
`tools/silent-hub/agent-bridge/config.json`(gitignore 대상)으로 복사하고 다음을
맞추십시오. 토큰 값은 저장소에 넣지 않습니다.

- `host`: `127.0.0.1`, `port`: `14674` 고정
  (트레이 감시 `tools/silent-hub/tray-config.json`의 포트와 일치)
- `token`: 임의로 생성해 이 파일에만 둡니다. 브리지는 `run.ps1`이
  이 파일에서 토큰과 URL을 읽으므로 볼트에 따로 넣지 않아도 됩니다.
- `models`: `junie`, `kilo`, `freebuff`, `cline`, `hermes` 다섯 개를
  `enabled: true`로 켭니다. `cline` 명령 경로
  (`$HOME\AppData\Roaming\npm\node_modules\cline\bin\cline`)가 실제
  설치 위치와 같은지 확인하십시오.

## 3. 토큰과 허용 채널

볼트에 다음 항목 이름으로 토큰을 넣으십시오. 같은 장비 재설치면 기존
항목이 그대로 살아 있습니다.

- `RELAY_SLACK_BOT_TOKEN`, `RELAY_SLACK_APP_TOKEN`

저장소 루트 `.env`에는 `AGENT_SLACK_ALLOWED_CHANNEL=auto`를 둡니다
(`.env.example` 참고). 없으면 브리지가 fail-closed로 종료합니다.

Slack 앱 자체(Socket Mode 켜기, 스코프, 채널 초대)는 저장소 밖
설정입니다. 앱을 새로 만들어야 하는 상황은 이 절차로 해결되지 않으며,
새 토큰을 발급해 위 볼트 항목을 교체해야 합니다.

## 4. 예약 작업 2개

모두 로그온 트리거, 현재 사용자 Interactive/Limited, 창 없이
`conhost.exe --headless`로 띄웁니다.

| 작업 이름 | 액션 | 작업 폴더 |
| --- | --- | --- |
| `agent-bridge` | `pythonw.exe "<repo>\tools\silent-hub\agent-bridge\middleware.py" --config "<repo>\tools\silent-hub\agent-bridge\config.json"` | `<repo>\tools\silent-hub\agent-bridge` |
| `slack-relay-bridge` | `conhost.exe --headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File "<repo>\tools\silent-hub\agent-bridge\slack\run-profile-bridge.ps1 -BotProfile relay"` | `<repo>` |

설정값은 두 작업 모두 다음으로 맞춥니다. 기본값으로 만들면 실행 시간
제한 72시간이 걸려 브리지가 3일 뒤 조용히 죽습니다.

- `RestartCount` 3, `RestartInterval` 1분
- `MultipleInstances` IgnoreNew
- `ExecutionTimeLimit` 무제한 (`PT0S`)

참고로 현재 desktop의 `agent-bridge` 작업은 재시작 0회,
`ExecutionTimeLimit` 72시간(`PT72H`)으로 위 값과 다릅니다. 재설치 때는
위 값으로 맞추십시오.

트레이 감시는 `tools/silent-hub/tray-config.json`에 이미 들어
있습니다. 작업 이름이 위 표와 같으면 그대로 감시됩니다.

## 5. 검증

1. 예약 작업 2개가 모두 Running인지 확인합니다.
2. `node` 프로세스가 정확히 1개인지 확인합니다(기본 봇,
   `bridge.mjs`, `--profile` 없음). 중복이면 옛 프로세스를 먼저
   종료하십시오.
3. 로그(`tmp/slack-relay-bridge.log`)에 이번 기동 시각 이후
   `Socket Mode connected`가 찍혔는지 확인합니다.
4. `config.json`의 토큰으로 `Authorization: Bearer <토큰>` 헤더를 붙여
   `GET http://127.0.0.1:14674/v1/models`를 호출했을 때 활성 모델
   목록이 나오는지 확인합니다.
   토큰 없이 호출하면 401이 정상입니다.
5. `#main-hub`에서 `@Relay /models`를 멘션해 스레드 답글이 오는지
   확인합니다.
