# Slack Cline

desktop의 Cline CLI를 Slack `#silent-전체` 채널에 Socket Mode로 연결해 `@Cline` 봇이 상시 응답하게 합니다.

## 준비

Slack 앱 토큰 두 개를 desktop `C:\Users\<user>\silent_sdk\.env`에 넣습니다. 값은 채팅이나 저장소에 적지 않습니다.

```text
CLINE_SLACK_BOT_TOKEN=xoxb-...
CLINE_SLACK_APP_TOKEN=xapp-...
```

채널에서 `/invite @Cline`으로 봇을 초대합니다.

## 실행

로그온 시 자동 실행을 위해 Windows 작업 스케줄러에 `Slack Cline` 작업을 등록해 두었습니다. 콘솔 창 없이 `conhost --headless`로 실행하고, `run.ps1`이 `.env`에서 토큰을 읽어 연결합니다.

```powershell
Start-ScheduledTask -TaskName 'Slack Cline'
Stop-ScheduledTask -TaskName 'Slack Cline'
Get-ScheduledTask -TaskName 'Slack Cline' | Select-Object TaskName, State
```

연결을 끊으려면 `cline.cmd connect --stop`을 실행합니다.
