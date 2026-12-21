# Slack Hermes

desktop의 Hermes 게이트웨이를 Slack `#silent-전체` 채널에 Socket Mode로 연결해 `@Hermes_Bot`이 상시 응답하게 합니다.

## 준비

Slack 앱 토큰 두 개를 desktop `C:\Users\silent\silent_sdk\.env`에 넣습니다. 값은 채팅이나 저장소에 적지 않습니다.

```text
HERMES_SLACK_BOT_TOKEN=
HERMES_SLACK_APP_TOKEN=
```

채널에서 `/invite @Hermes_Bot`으로 봇을 초대해야 응답합니다.

새 에이전트를 채널에 초대하면 Hermes가 해당 사용자를 인식하려면 게이트웨이를 재시작해야 합니다. 허용 목록은 게이트웨이 시작 시점에 한 번 정해지기 때문입니다.

## 실행

예약 작업 `Slack Hermes`가 `run.ps1`을 창 없이 실행합니다. `run.ps1`은 `.env`의 `HERMES_SLACK_*` 값을 게이트웨이 프로세스 환경 변수 `SLACK_BOT_TOKEN`·`SLACK_APP_TOKEN`으로 넘긴 뒤 Hermes 자체 런처(`%LOCALAPPDATA%\hermes\gateway-service\Hermes_Gateway.vbs`)를 실행합니다. 토큰 값은 저장소 `.env`에만 있고 다른 파일에 복사하지 않습니다.

Hermes는 `%LOCALAPPDATA%\hermes\.env`를 덮어쓰기 방식으로 읽으므로, 그 파일에 빈 `SLACK_BOT_TOKEN=`·`SLACK_APP_TOKEN=` 줄이 있으면 넘긴 값을 지웁니다. `run.ps1`은 시작할 때 빈 줄만 제거하고 값이 있는 줄은 건드리지 않습니다.

Hermes 업데이트가 로그인 항목(`Startup\Hermes_Gateway.vbs`)을 되돌리면 토큰 없이 게이트웨이를 띄워 예약 작업과 경합하므로, `devices/desktop/scripts/setup-slack-hermes.ps1`을 다시 실행해 백업하고 지웁니다. 원래 로그인 항목은 같은 폴더에 `Hermes_Gateway.original.vbs.bak`으로 남습니다.

```powershell
hermes gateway status
hermes gateway stop
Start-ScheduledTask -TaskName 'Slack Hermes'
```

## 보호된 지침 파일 승인 규칙

Hermes는 `AGENTS.md`, `CLAUDE.md`, `SOUL.md`, `.cursorrules`를 보호된 지침 파일로 분류해 `write_file`/`patch` 호출마다 1회 승인(`Allow Once`/`Deny`)만 받습니다. 보안 게이트(`security.protected_instruction_files`)는 기본값(`true`)을 유지하고, 대신 다음 규칙을 따릅니다.

1. 보호된 지침 파일을 수정할 때는 줄 단위 `patch`를 여러 번 호출하지 말고, **변경 사항을 모아 `write_file` 1회(또는 단일 패치)로 한 번에 반영**합니다.
2. 승인 요청 시에는 수정할 **파일 경로와 변경 내용 요약**을 함께 적습니다.
3. 승인 카드를 우회하려고 터미널 명령으로 지침 파일을 직접 덮어쓰지 않습니다.

