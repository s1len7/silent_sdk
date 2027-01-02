# platform-windows

Windows 트레이 전용 구현입니다. 코어는 상위 폴더에 있습니다.

`tray-status.ps1`은 `tray-config.json`의 `services`를 읽어 `process`(실행 파일 이름)와 `match`(명령줄 글자)로 실행 중 여부를 판정하고, `launch`가 있는 프로그램이 죽어 있으면 다시 띄웁니다.

모니터 페이지에서 `launch` 서비스를 중지하면 저장소 `tmp/stopped-<name>.flag` 파일이 생기고, 그 파일이 있는 동안 `tray-status.ps1`은 다시 띄우지 않습니다. `core_service._stopped_flag`와 같은 경로를 씁니다.

`layout-fix-lib.ps1`은 PowerToys Workspaces 작업 세트를 실행한 뒤 저장된 창 위치·크기를 다시 맞추는 공용 도우미입니다(`Get-LayoutFixCliPath`·`Get-LayoutFixWorkspace`·`Initialize-LayoutFixApi`·`Sync-LayoutFixWindow`·`Get-LayoutFixOutcome`). `tray-status.ps1`의 `Invoke-LayoutFix`(메뉴 `🧩 레이아웃 바로잡기`·전역 단축키 `Ctrl+Alt+W`)는 이 파일을 dot-source해 자식 PowerShell/conhost 없이 `PowerToys.WorkspacesCLI.exe launch --name <세트> --timeout 60`을 `ProcessStartInfo`(`UseShellExecute=$false`, `CreateNoWindow=$true`, stdout/stderr 리다이렉트 없음)로 직접 띄우고 100ms WinForms 타이머로 `HasExited`를 폴링합니다. 실행 중에는 트레이 아이콘이 DeepSkyBlue 점+흰 배지로 바뀌고 툴팁(63자 제한)과 메뉴 항목(비활성화 + TUI와 같은 Braille 스피너 `⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏` 100ms 회전)이 진행 상태를 보여 줍니다. 중복 클릭·단축키는 `layout-fix-skip`(`reason=already-running`)으로 기록하고 무시하며, 70초 감시 타이머를 넘기면 자식을 종료하고 `finally`에서 실행 상태·아이콘·툴팁·메뉴를 복원합니다. 풍선(`Show-TrayNotice`)은 3초 이상 지연될 때(`레이아웃 정렬 중...`)와 실패(종료 코드별 문구)일 때만 띄우고 시작·성공 풍선은 없습니다. 종료 후 `tmp/logs/tray-events.log`에 `layout-fix-start`/`layout-fix-done`(`cli_ms`·`correct_ms`·`total_ms`·`exit_code`·`corrected`·`skipped`·`missing`·`recorrected`)을 남기며, 보정 후 rect를 다시 읽어 비동기 DPI 재조정이 있으면 최대 2회 재보정합니다. `layout-fix.ps1`은 같은 라이브러리를 쓰는 수동/CLI 디버깅용 진입점입니다.

`open-web-widget.ps1`은 웹 위젯 창의 공용 싱글톤 실행기입니다. 같은 제목 패턴의 위젯 창(또는 `-MatchTab` 지정 시 일반 탭)이 있으면 포커스만 옮기고, 없으면 Chrome `--app=` 세로 창(기본 390×844)을 1번 메인모니터 `WorkingArea` 정중앙(`--window-position`)에 엽니다. 창·탭 탐색과 포커스 이동은 `web-widget.ps1`에 모아 두어 실행기와 `../youtube/youtube-singleton.ps1`이 함께 씁니다. `launch-widget.ps1`은 remote-mcp용 허용 목록 진입점으로 Home Assistant·YouTube 위젯을 이 실행기로 연결합니다. Chrome 내장 자동 PiP(탭 전환·다른 창에 가려짐) 설정은 [`../youtube/setup-youtube-pip.ps1`](../youtube/setup-youtube-pip.ps1)과 [`../youtube/README.md`](../youtube/README.md)의 `자동 PiP (Chrome 내장)` 절을 봅니다.

Windows가 아닌 OS에서 같은 기능이 필요하면 `platform_ops.open_web_widget`(macOS·Linux는 `../control-chat-ui/window_probe.py` 캡션 탐색 + Chrome `--app=` 또는 기본 브라우저 폴백)을 씁니다. `launch_widget.py`도 Windows 외에는 이 공용 도우미로 폴백하며, `restart-hub.ps1`에 해당하는 POSIX 동작은 `platform_ops.restart_tray`가 맡습니다.
