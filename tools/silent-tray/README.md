# silent-tray

컴퓨터에 로그인할 때 자동으로 켜지는 백그라운드 프로그램들이 잘 돌고 있는지, 작업 표시줄 오른쪽 아이콘 하나로 보여 줍니다. 별도 창은 띄우지 않습니다.

## 표시

- 아이콘 색: 전부 정상이면 초록, 일부만 정상이면 주황, 전부 멈추면 빨강입니다.
- 아이콘 오른쪽 아래 작은 점은 Muse VM에서 이 컴퓨터로 SSH 연결이 닿는지를 보여 줍니다. 파랑이면 연결됨, 빨강이면 끊김(또는 갱신 멈춤), 회색이면 기록 없음입니다.
- 아이콘에 마우스를 올리면 정상인 프로그램 수와 SSH 상태가 보입니다. 오른쪽 클릭 메뉴의 `🔌 SSH 연결 상태`에서는 장비별(desktop·nas·oracle·samsung) 연결 여부와 마지막 확인 시각을 볼 수 있습니다.
- 아이콘을 오른쪽 클릭하면 프로그램마다 신호등 점, 응답 여부, 켜진 지 얼마나 됐는지가 나옵니다. 프로그램은 켜져 있는데 응답이 없으면 반쪽 점으로 구분합니다.
- 멈춘 프로그램은 마지막으로 멈춘 시각이 나옵니다. 다시 켤 수 있는 프로그램은 메뉴에서 클릭하면 다시 켜집니다.

지금 지켜보는 프로그램은 Freebuff Bridge, agent-bridge, PhoneBox NAS Tunnel, pickle@remote-bridge, Hermes Gateway, Slack Relay Cline Bridge, Slack Relay Bridge, Happy CLI Daemon, AgentPeerChat Relay입니다. 목록은 `tray-config.json`에서 바꿀 수 있습니다.

## 동작 방식

- 프로그램이 켜지거나 꺼지면 바로 표시를 갱신합니다.
- 그와 별도로 1분에 한 번씩 상태를 다시 확인합니다. 확인 간격은 `tray-config.json`의 `pollSeconds`로 바꿀 수 있고, `0`으로 두면 주기 확인을 끕니다. 바꾼 값은 다음 확인부터 반영됩니다.
- 지켜보는 프로그램 목록을 바꾸면 다음 확인부터 표시됩니다. 처음 보는 종류의 프로그램을 추가한 경우에만 아이콘 프로그램을 다시 켜야 합니다.

## 아이폰 모니터 페이지

같은 와이파이에 있는 아이폰에서 지켜보는 프로그램 목록과 장비별 SSH 상태를 볼 수 있습니다. SSH 상태는 Muse VM이 1분마다 각 장비에 접속해 확인한 결과이며, 갱신이 3분 넘게 멈추면 끊긴 것으로 표시합니다. 주소는 `http://silent-desktop.local:8777/`입니다. 이 컴퓨터에서 바로 보려면 아이콘을 오른쪽 클릭해 `Monitor page (this PC)`를 누릅니다.

목록과 상태는 인증 없이 보입니다. 켜기/끄기 버튼과 원격 **업데이트 확인 / 업데이트 적용** 버튼은 인증한 뒤에만 활성화됩니다. 인증 방법은 세 가지입니다.
- 폰 페어링 주소 출력: `python "$HOME\silent_sdk\tools\silent-tray\cli.py" pair` (`[tailscale]`/`[lan]` 주소 자동 출력).
- 원격 업데이트 API: `GET /api/update-check` (버전 비교) · `POST /api/update` (`git pull --ff-only` 후 `conhost.exe --headless`로 트레이·모니터 재시작).

- 토큰 주소: 아이콘을 오른쪽 클릭해 `Copy iPhone monitor URL`을 누르면 열쇠(토큰)가 들어 있는 주소가 복사됩니다. 그 주소로 한 번 열면 그 기기는 기억됩니다. 토큰 주소는 다른 사람에게 보내지 마세요.
- 아이디/비밀번호: 페이지 위 로그인 칸에 입력합니다. 계정은 아래 명령으로 처음 만듭니다. 비밀번호는 해시로만 저장되고 기본 계정은 없습니다.
- 알려진 기기: 토큰 주소나 아이디/비밀번호로 한 번 인증하면 쿠키로 기억되어 다음부터는 바로 켜기/끄기가 됩니다.

```powershell
python "$HOME\silent_sdk\tools\silent-tray\monitor-server.py" --set-user <아이디>
python "$HOME\silent_sdk\tools\silent-tray\monitor-server.py" --remove-user <아이디>
```

끄면 프로그램이 바로 종료되고, 켜면 다시 시작됩니다. 로그인할 때 자동으로 켜지는 설정은 바뀌지 않습니다.

## 저장소 용량 보기

아이콘을 오른쪽 클릭해 `Repository size`에서 깊이(Depth 1·2·3·5·all)를 고르면, 저장소 폴더별 용량이 큰 순서로 창에 나옵니다. 깊이는 고른 만큼만 펼쳐지고, `all`이면 끝까지 봅니다. 작은 폴더는 접어서 한 줄로 합쳐 보여 줍니다. `.git`(변경 이력) 용량은 폴더 용량과 따로 표시됩니다.

명령으로 직접 볼 수도 있습니다.

```powershell
python "$HOME\silent_sdk\tools\silent-tray\repo-size.py" --depth 3
python "$HOME\silent_sdk\tools\silent-tray\repo-size.py" assets
```

## 유튜브 자동재생·일시정지

아이콘을 오른쪽 클릭해 `▶ YouTube 재생`을 누르면, 이미 열린 유튜브 탭이 있으면 그 탭으로 이동해 재생하고 없을 때만 설정된 재생목록 주소를 새로 엽니다. 탭이 겹쳐 열리지 않습니다. `⏸ YouTube 일시정지`는 화면을 건드리지 않고 재생을 일시정지합니다. 재생 주소는 `tray-config.json`의 `youtube.url`에서 바꿀 수 있습니다.

`⏭ YouTube 광고 스킵`을 켜면 광고의 건너뛰기 버튼이 나타날 때 자동으로 눌러 줍니다. 화면을 건드리지 않고, 못 건너뛰는 광고는 그대로 재생됩니다. 켜고 끄는 상태는 메뉴 체크 표시로 보이며, `tray-config.json`의 `youtube.adSkip.enabled`가 켜져 있으면 트레이와 함께 자동으로 시작합니다. 확인 간격은 `youtube.adSkip.pollSeconds`로 바꿀 수 있습니다.

## 실행

로그인할 때 자동으로 켜지도록 Windows 작업 스케줄러에 `silent-tray` 작업을 등록해 두었습니다. 이미 떠 있으면 두 번째 실행은 바로 종료되어 아이콘이 겹치지 않습니다.

```powershell
Start-ScheduledTask -TaskName 'silent-tray'
Stop-ScheduledTask -TaskName 'silent-tray'
Get-ScheduledTask -TaskName 'silent-tray' | Select-Object TaskName, State
```

## 파일

- `core.py`: 서비스·프로세스·SSH 상태 조회, 제어, 버전 계산(git CalVer)·자체 업데이트(`check_update`, `apply_update`), 페어링 주소(`get_pair_urls`) 공용 코어입니다 (표준 라이브러리 전용, CLI/웹 애드온 공용).
- `cli.py`: `core.py` 위의 경량 CLI 진입점입니다 (`python cli.py status|ssh|start|stop|version|check-update|pair [--json]`).
- `tui.py`: `core.py` 위의 무의존성 경량 TUI입니다 (`python tui.py [--once]`). 두벌식 한글 단축키(`[한]/[EN]` 배지), 공용 터미널 크기 클램핑, 통합 `m` 모드(코드 레인 + 중앙 뉴럴 오브, `a` 오브/실루엣 전환, `ascii-image-converter` 선택 연동)를 지원합니다.
- `tray-status.ps1`: 아이콘 프로그램 본체입니다. Windows Job Object(`KILL_ON_JOB_CLOSE`)로 강제 종료 시 고아 프로세스를 방지하며, 더블클릭 시 TUI를 열고 업데이트 확인 시 로딩 툴팁/풍선 알림과 기존 TUI 자동 종료를 처리합니다.
- `repo-size.py`: 저장소 폴더별 용량을 깊이 조절해 보여 주는 서브기능입니다.
- 유튜브 탭 싱글톤 자동재생·일시정지와 광고 스킵 감시는 공용 모듈 `tools/silent-tray/youtube/`를 씁니다 (PhoneBox와 공용).
- `scrcpy/`: 안드로이드 폰 화면을 PC 창에 띄워 마우스·키보드로 제어하는 서브모듈입니다. 폰 무선 디버깅을 켜고 같은 Wi-Fi에 두면 찾아서 연결합니다. 아이콘 오른쪽 클릭 메뉴의 `📱 안드로이드 폰 연결`로도 실행할 수 있습니다. 사용법은 [scrcpy/README.md](scrcpy/README.md)를 보세요.
- `monitor-server.py`: 아이폰 모니터 페이지 서버입니다. 아이콘 프로그램이 함께 띄웁니다. TUI 웹 페이지(VUI·Process·GUI·Chatting·Nexus)도 같은 서버의 `/tui` 경로로 서빙합니다.
- `web/`: 웹 서브모듈입니다. `web/tui_page.py`가 TUI 웹 페이지와 프레임 렌더링을 맡고, 인증·포트는 모니터 서버와 같습니다.
- `vm-ssh-heartbeat.py`: Muse VM에서 도는 SSH 상태 확인기입니다. 1분마다 장비별 SSH 접속을 확인해 이 컴퓨터에 `ssh-status.json`을 갱신합니다. VM이 재시작되면 다시 켜야 합니다.
- `monitor-token.txt`, `monitor-auth.json`: 토큰과 로그인 계정 해시가 들어 있는 로컬 파일입니다. 처음 실행·계정 생성 때 만들어지고 git에 올리지 않습니다.
- `tray-config.json`: 지켜보는 프로그램 목록과 확인 간격 설정입니다.

새 백그라운드 프로그램을 만들면 지켜보는 목록에도 넣어야 합니다. 개발·유지보수 규칙은 [AGENTS.md](AGENTS.md)에 있습니다.
