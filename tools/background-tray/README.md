# Background Tray

컴퓨터에 로그인할 때 자동으로 켜지는 백그라운드 프로그램들이 잘 돌고 있는지, 작업 표시줄 오른쪽 아이콘 하나로 보여 줍니다. 별도 창은 띄우지 않습니다.

## 표시

- 아이콘 색: 전부 정상이면 초록, 일부만 정상이면 주황, 전부 멈추면 빨강입니다.
- 아이콘에 마우스를 올리면 정상인 프로그램 수가 보입니다.
- 아이콘을 오른쪽 클릭하면 프로그램마다 신호등 점, 응답 여부, 켜진 지 얼마나 됐는지가 나옵니다. 프로그램은 켜져 있는데 응답이 없으면 반쪽 점으로 구분합니다.
- 멈춘 프로그램은 마지막으로 멈춘 시각이 나옵니다. 다시 켤 수 있는 프로그램은 메뉴에서 클릭하면 다시 켜집니다.

지금 지켜보는 프로그램은 Freebuff Bridge, Open Agent Relay, PhoneBox NAS Tunnel, Remote Bridge, Hermes Gateway, Slack Relay Cline Bridge, Slack Relay Bridge, Happy CLI Daemon, AgentPeerChat Relay Hermes입니다. 목록은 `tray-config.json`에서 바꿀 수 있습니다.

## 동작 방식

- 프로그램이 켜지거나 꺼지면 바로 표시를 갱신합니다.
- 그와 별도로 1분에 한 번씩 상태를 다시 확인합니다. 확인 간격은 `tray-config.json`의 `pollSeconds`로 바꿀 수 있고, `0`으로 두면 주기 확인을 끕니다. 바꾼 값은 다음 확인부터 반영됩니다.
- 지켜보는 프로그램 목록을 바꾸면 다음 확인부터 표시됩니다. 처음 보는 종류의 프로그램을 추가한 경우에만 아이콘 프로그램을 다시 켜야 합니다.

## 실행

로그인할 때 자동으로 켜지도록 Windows 작업 스케줄러에 `Background Tray` 작업을 등록해 두었습니다. 이미 떠 있으면 두 번째 실행은 바로 종료되어 아이콘이 겹치지 않습니다.

```powershell
Start-ScheduledTask -TaskName 'Background Tray'
Stop-ScheduledTask -TaskName 'Background Tray'
Get-ScheduledTask -TaskName 'Background Tray' | Select-Object TaskName, State
```

## 파일

- `tray-status.ps1`: 아이콘 프로그램 본체입니다.
- `tray-config.json`: 지켜보는 프로그램 목록과 확인 간격 설정입니다.

새 백그라운드 프로그램을 만들면 지켜보는 목록에도 넣어야 합니다. 개발·유지보수 규칙은 [AGENTS.md](AGENTS.md)에 있습니다.
