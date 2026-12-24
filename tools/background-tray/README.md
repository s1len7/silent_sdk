# Background Tray

로그온 때 자동 시작하는 백그라운드 서비스 상태를 작업 표시줄 트레이 아이콘으로 보여 줍니다. 서비스 창은 띄우지 않습니다.

## 표시

- 트레이 아이콘 색: 전부 정상이면 초록, 일부만 정상이면 주황, 전부 멈추면 빨강입니다.
- 아이콘에 마우스를 올리면 정상인 서비스 수가 보입니다.
- 오른쪽 클릭 메뉴에는 서비스마다 신호등 점, 포트 응답 여부, 실행 시간이 나옵니다. 프로세스는 살아 있는데 포트 응답이 없으면 반쪽 점으로 구분합니다.
- 멈춘 서비스는 마지막으로 멈춘 시각이 나오고, 작업 스케줄러 작업이 있는 서비스는 클릭하면 다시 띄웁니다.

감시 대상은 `tray-config.json`의 `services` 목록입니다. 지금은 Freebuff Bridge(7799), Open Agent Relay(14674), PhoneBox NAS Tunnel(8770), Remote Bridge(8790), Hermes Gateway, Slack Relay Cline Bridge, Slack DuckChat Bridge, Slack Relay Bridge, Happy CLI Daemon(이상 프로세스만)입니다.

## 동작 방식

- 기본은 이벤트 방식입니다. 감시 대상 프로세스가 뜨거나 죽으면 WMI 이벤트로 바로 갱신합니다.
- 검증 폴링을 주기마다 한 번씩 합니다. 간격은 `tray-config.json`의 `pollSeconds`로 바꿀 수 있고, 기본값은 60초입니다. `0`이면 폴링을 끕니다. 값을 바꾸면 다음 주기부터 반영됩니다.
- 설정 파일은 갱신할 때마다 다시 읽으므로, `services`에 항목을 추가하면 다음 폴링부터 표시됩니다. 프로세스 이름이 새 종류인 서비스를 추가한 경우에만 이벤트 감시를 위해 트레이 재시작이 필요합니다.

## 감시 목록 유지

헤드리스 상시 서비스나 로그인 예약 작업을 새로 만들면 같은 작업에서 `tray-config.json`의 `services`에 추가합니다. 상시 서비스가 아닌 1회성·주기 실행 작업은 `exemptTasks`에, 아직 가동하지 않는 Slack 브리지는 `exemptSources`에 이유와 함께 적습니다. `.githooks/check-tray-services.sh`가 `tools/slack-*/run*.ps1` 실행기와 예약 작업 등록 스크립트를 대조해, 목록에도 예외에도 없는 항목이 있으면 커밋과 CI를 막습니다.

## 실행

로그온 시 자동 실행을 위해 Windows 작업 스케줄러에 `Background Tray` 작업을 등록해 두었습니다. 콘솔 창 없이 `conhost --headless`로 실행합니다. 싱글톤이라 이미 떠 있으면 두 번째 실행은 바로 종료되고 아이콘이 중복되지 않습니다.

```powershell
Start-ScheduledTask -TaskName 'Background Tray'
Stop-ScheduledTask -TaskName 'Background Tray'
Get-ScheduledTask -TaskName 'Background Tray' | Select-Object TaskName, State
```

## 파일

- `tray-status.ps1`: 인디케이터 본체입니다.
- `tray-config.json`: 감시 대상(`services`), 예외 목록(`exemptTasks`, `exemptSources`), 폴링 간격 설정입니다.
