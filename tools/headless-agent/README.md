# headless-agent

Junie, Cline 같은 CLI 에이전트를 예약 작업으로 돌릴 때 자식 콘솔 창이 사용자 화면에 떴다 사라지지 않게 등록하는 도구입니다.

## 왜 S4U인가

`conhost.exe --headless`는 부모 콘솔만 숨깁니다. 에이전트가 도구 실행마다 PowerShell·Git 자식 프로세스를 만들면 그 자식 콘솔이 대화형 세션(세션 1)에 창으로 생깁니다. 2026-12-24 desktop 실측에서 75초 동안 세션 1에 새 프로세스 229개가 생겼습니다.

예약 작업 주체를 `LogonType S4U`로 두면 세션 0에서 실행돼 자식 콘솔이 사용자 화면에 생기지 않습니다. 비밀번호를 저장하지 않습니다.

## 사용법

명령줄로 등록합니다.

```powershell
.\register-agent-task.ps1 -TaskName m11-junie-x -CommandLine 'junie --task "tmp\x.md 파일을 읽고 수행해" > tmp\x.log 2>&1' -WorkingDirectory %USERPROFILE%\silent_sdk -Start
```

스크립트로 등록합니다.

```powershell
.\register-agent-task.ps1 -TaskName slack-relay-cline -ScriptPath %USERPROFILE%\silent_sdk\tools\silent-tray\agent-bridge\slack\run-profile-bridge.ps1 -BotProfile cline -KeepTask
```

기존 작업을 바꿀 때는 주체만 교체합니다.

```powershell
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
Set-ScheduledTask -TaskName <작업 이름> -Principal $principal
```

## 주의

- 일회성 작업은 `-Start` 여부와 관계없이 끝나면 스스로 지워집니다. 상시 작업만 `-KeepTask`를 명시합니다. 같은 이름으로 다시 등록하면 덮어쓰므로, 매번 새 이름을 짓지 말고 고정 이름을 재사용합니다.
- 로그인처럼 화면 입력이 필요한 작업은 S4U로 바꾸지 않습니다.
- S4U는 네트워크 자격 증명을 저장하지 않으므로, 네트워크 공유 접근이 필요한 작업은 따로 확인합니다.
