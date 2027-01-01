# agent-headless

세션 0 예약 작업으로 CLI 에이전트를 돌리는 스크립트 모음이다. 자식 콘솔 창이 사용자 화면에 뜨지 않게 등록하고, 예약 작업 삭제 전 백업을 검증하며, 세션 0에 남은 Hermes 게이트웨이를 정리한다.

## 구성

- `register-agent-task.ps1` — Junie, Cline 등을 S4U 예약 작업으로 등록
- `remove-scheduled-task.ps1` — 예약 작업 XML 백업을 검증한 뒤에만 삭제
- `run-hermes-headless.ps1` — 세션 0 Hermes 실행 후 잔여 게이트웨이 정리

## 예약 작업 등록 (`register-agent-task.ps1`)

### 왜 S4U인가

`conhost.exe --headless`는 부모 콘솔만 숨깁니다. 에이전트가 도구 실행마다 PowerShell·Git 자식 프로세스를 만들면 그 자식 콘솔이 대화형 세션(세션 1)에 창으로 생깁니다. 2026-12-24 desktop 실측에서 75초 동안 세션 1에 새 프로세스 229개가 생겼습니다.

예약 작업 주체를 `LogonType S4U`로 두면 세션 0에서 실행돼 자식 콘솔이 사용자 화면에 생기지 않습니다. 비밀번호를 저장하지 않습니다.

### 사용법

명령줄로 등록합니다.

```powershell
.\register-agent-task.ps1 -TaskName m11-junie-x -CommandLine 'junie --task "tmp\x.md 파일을 읽고 수행해" > tmp\x.log 2>&1' -WorkingDirectory %USERPROFILE%\silent_sdk -Start
```

스크립트로 등록합니다.

```powershell
.\register-agent-task.ps1 -TaskName slack-relay-cline -ScriptPath %USERPROFILE%\silent_sdk\tools\silent-hub\agent-bridge\slack\run-profile-bridge.ps1 -BotProfile cline -KeepTask
```

기존 작업을 바꿀 때는 주체만 교체합니다.

```powershell
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
Set-ScheduledTask -TaskName <작업 이름> -Principal $principal
```

### 주의

- 일회성 작업은 `-Start` 여부와 관계없이 끝나면 스스로 지워집니다. 상시 작업만 `-KeepTask`를 명시합니다. 같은 이름으로 다시 등록하면 덮어쓰므로, 매번 새 이름을 짓지 말고 고정 이름을 재사용합니다.
- 로그인처럼 화면 입력이 필요한 작업은 S4U로 바꾸지 않습니다.
- S4U는 네트워크 자격 증명을 저장하지 않으므로, 네트워크 공유 접근이 필요한 작업은 따로 확인합니다.

## 예약 작업 삭제 (`remove-scheduled-task.ps1`)

되돌리기 어려운 삭제를 백업 검증 뒤에만 수행하는 래퍼다.

```powershell
# 백업만 (삭제 안 함)
powershell -File tools\agent-headless\remove-scheduled-task.ps1 -TaskName '작업 이름' -BackupOnly

# 백업 확인 후 삭제
powershell -File tools\agent-headless\remove-scheduled-task.ps1 -TaskName '작업 이름1','작업 이름2'
```

- 각 작업의 XML을 `tmp/task-backup/`에 내보내고, 파일이 있고 비어 있지 않을 때만 삭제한다.
- 하나라도 백업에 실패하면 그 작업은 지우지 않고 전체를 중단한다.
- 복원: `Register-ScheduledTask -TaskName '이름' -Xml (Get-Content 백업.xml -Raw)`

## 세션 0 Hermes 래퍼 (`run-hermes-headless.ps1`)

세션 0(SSH)에서 Hermes CLI를 실행할 때 쓰는 정리 래퍼다.

```powershell
powershell -File tools\agent-headless\run-hermes-headless.ps1 -z '질문'
```

- 실행 전후 세션 0 게이트웨이를 대조해, 새로 생긴 것만 `hermes gateway stop`으로 정리한다.
- 정리 뒤에도 세션 0 게이트웨이가 남으면 오류로 끝낸다.
- GUI 앱 실행 요청은 이 래퍼가 아니라 사용자 세션에 창을 띄우는 것으로 처리한다.
