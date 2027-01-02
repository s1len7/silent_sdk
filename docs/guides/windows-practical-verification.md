# Windows 실기 검증 체크리스트 (`silent-hub`)

Linux CI의 단위·정적 테스트로는 확인할 수 없는 Windows 11 실기 동작 7가지를 한 번에 점검하는 체크리스트입니다. 배경은 [#142](https://github.com/s1len7/silent_sdk/issues/142)이고, 2027-01-02 `main` 시점의 코드(PR #131·#132·#137·#159·#162·#164 포함)를 기준으로 적었습니다.

## 공통 준비

- **환경**: Windows 11, Windows Terminal 1.22 이상(기본 터미널), PowerShell 5.1, 저장소 최신 `main`(`git pull`), Python 실행 파일(`py -3` 또는 `python`), `tools\silent-hub\requirements-hub.txt` 설치.
- **silent-hub 준비**: `devices\desktop\scripts\setup-silent-hub.ps1`로 트레이 예약 작업 `silent-hub`를 등록·실행합니다. 6번(Windows Sandbox)은 `devices\desktop\scripts\setup-sandbox.ps1`도 관리자 권한으로 한 번 실행해 둡니다(Windows Sandbox 기능 활성화·재부팅 포함).
- **TUI 여는 법**: 작업 표시줄 알림 영역의 silent-hub 트레이 아이콘을 **더블클릭**합니다. 진단용으로 저장소 루트에서 `python tools\silent-hub\tui.py`를 직접 실행해도 되지만, 1번(창 중앙 배치)과 6번(Sandbox 예약 작업)은 트레이 경유가 정본입니다.
- **창 크기**: 1번은 새 창 그대로, 3번만 최대화하고, 나머지는 최대화하지 않은 100×30 안팎에서 점검합니다. 터미널 열×행 수는 Windows Terminal 설정이나 창 크기를 조절할 때 표시되는 값을 적어 둡니다.
- **기록 규칙**: 항목마다 `- [ ] 통과`에 체크표시(`x`)를 합니다. 실패하면 그 항목은 체크하지 말고 ① 기대와 실제, ② 전체 화면 스크린샷(탭 바·상태줄 포함), ③ 터미널 크기(열×행)와 Windows 디스플레이 배율, ④ 관련 상태 파일(`tmp\voice-caption.json`·`tmp\scrcpy-pair.json` 등, 비밀값 제외), ⑤ 오류 문구 원문을 남깁니다.
- **키 표기**: `Tab`·`Shift+Tab`·`1`~`9` 같은 단축키는 두벌식 한글 입력 상태에서도 같은 위치의 영문 키로 동작합니다. 글자·숫자를 입력칸에 넣는 단계에서는 한글 입력이 그대로 들어가므로 필요하면 영문 입력으로 바꿉니다.
- **자동 테스트 정본**: 각 항목의 기대 동작은 아래 테스트가 고정합니다. 실패하면 먼저 이 테스트들이 통과하는지 CI·로컬에서 확인합니다.

| 항목 | 자동 테스트 |
| --- | --- |
| 1. 창 중앙 배치 | `tools/silent-hub/tests/test_tray_tui_singleton.py` |
| 2. 캡션 신호등·최소화 | `tools/silent-hub/tests/test_ui_polish.py`, `test_nexus_minimize.py` |
| 3. M11 최대화 열 수 | `tools/silent-hub/tests/test_m11_grid.py` |
| 4. 탭 전환·오버레이 차단 | `tools/silent-hub/tests/test_control_keys_unified.py` |
| 5. Settings 새로고침 | `tools/silent-hub/tests/test_control_keys_unified.py` |
| 6. Sandbox Enter | `tools/silent-hub/tests/test_header_phones_sandbox.py` |
| 7. Phones 페어링 미리 채우기 | `tools/silent-hub/tests/test_phones_pair_memory_tailscale.py` |

## 1. `Set-TuiWindowCentered` — 새 TUI 창과 다시 연 TUI 창이 메인 모니터 작업 영역 정중앙에 뜨는가

### 사전 조건

- 트레이(`silent-hub` 예약 작업)가 실행 중이고, TUI 창은 닫혀 있어야 합니다(Services 탭에서 `Esc`/`q`로 종료하거나 콘솔 창을 닫습니다).
- 모니터가 2대 이상이면 1번(주 모니터)의 **작업 영역(rcWork: 작업 표시줄을 뺀 영역)**이 기준입니다. 작업 영역은 WinForms `WorkingArea`가 아니라 Win32 `MonitorFromPoint({0,0}, MONITOR_DEFAULTTOPRIMARY)` + `GetMonitorInfoW`의 `rcWork`로 읽어 `GetWindowRect`·`SetWindowPos`와 같은 좌표계를 씁니다(디스플레이 배율이 다른 모니터 구성 포함).
- TUI 창이 Windows Terminal이 호스팅한 숨은 콘솔(`PseudoConsoleWindow`)이면 화면에 보이는 창이 없어 중앙 이동을 할 수 없습니다. 이 경우에도 중복 창을 띄우지 않고 진단 로그만 남기므로, 실패로 적고 `tmp\logs\tray-events.log`의 `tui-handle-zero`/`tui-center-skip` 기록을 첨부합니다.

### 실행 절차

1. 트레이 아이콘을 더블클릭해 새 TUI 창을 엽니다.
2. 창이 화면 어디에 놓였는지 전체 화면을 캡처합니다(모니터 윗변·아랫변·작업 표시줄까지 보이게).
3. (선택) 화면 왼쪽·오른쪽 여백과 위·아래 여백(작업 표시줄 제외)이 거의 같은지 봅니다.
4. TUI가 열린 상태에서 트레이 아이콘을 한 번 더 더블클릭합니다.
5. 창을 **최소화**한 뒤 트레이 아이콘을 더블클릭합니다.
6. (모니터 2대 이상) 창을 2번 모니터로 끌어 옮긴 뒤 트레이 아이콘을 더블클릭합니다.
7. 창을 1번 모니터에서 **최대화**한 뒤 트레이 아이콘을 더블클릭합니다.
8. (모니터 2대 이상) 창을 **복원해 2번 모니터로 옮긴 뒤 그 모니터에서 최대화**하고 트레이 아이콘을 더블클릭합니다.

### 기대 화면·로그

- 창 크기는 그대로이고, 작업 영역 안에서 가로·세로 모두 가운데에 놓입니다. 위치는 `X = 작업영역.Left + max(0, (작업영역.너비 − 창너비) / 2)`, `Y = 작업영역.Top + max(0, (작업영역.높이 − 창높이) / 2)`(소수점 버림)입니다.
- `SetWindowPos` 뒤 `GetWindowRect`로 실제 위치를 다시 확인하고, 계산한 중앙에서 2px를 넘게 어긋나면 현재 크기로 한 번 더 보정합니다. 그래도 어긋나면 콘솔에 `WARN tui center off-target pid=<PID> expected=<X>,<Y> after=<L,T,R,B> offset=<DX,DY>`가 남고 `tui-center` 이벤트의 `reason`이 `move-offset`(또는 `setwindowpos-failed`)이 됩니다.
- 4·5·6번처럼 이미 TUI가 떠 있을 때는 새 창이 생기지 않고 기존 창이 최소화에서 복원(`SW_RESTORE`)된 뒤 1번 메인모니터 작업 영역 정중앙으로 옮겨지고 앞으로 나옵니다(`SetForegroundWindow`, 포그라운드 락으로 실패하면 `AttachThreadInput` 폴백, Alt 키 주입 없음).
- 7번(1번 모니터에서 최대화)은 크기·최대화 상태를 그대로 두고 앞으로만 나옵니다(중앙 이동 생략, `reason=maximized-primary`).
- 8번(다른 모니터에서 최대화)은 그 모니터에서 `SW_RESTORE`로 복원한 뒤 1번 모니터 작업 영역 정중앙으로 옮겨지고 앞으로 나옵니다(`reason=maximized-other-monitor`).
- 예약 작업 트레이는 `conhost.exe --headless`라 콘솔 표준 출력이 파일로 남지 않습니다. 그래서 결과는 **`tmp\logs\tray-events.log`**에 logfmt 한 줄로 남습니다(트레이를 보이는 PowerShell 콘솔에서 직접 실행하면 같은 내용이 콘솔에도 `tui centered …` 형태로 보입니다):
  - 공통 필드: `hwnd`(창 핸들), `pid`, `before`(`left,top,right,bottom`), `after`, `work_area`(`left,top,right,bottom`), `reason`, `process`, `window_class`, `window_title`, `visible`, `offset`(실제−계산 좌표), `probe_hwnd`(핸들이 0일 때 찾은 프로세스 소유 창).
  - 정상(새 창): 콘솔 `tui started pid=<PID>` 다음 `tui centered pid=<PID> at=<X>,<Y> size=<W>x<H>`, `tray-events.log`에 `msg=tui-center … reason=centered`
  - 이미 열려 있을 때: 콘솔 `tui centered …` 다음 `tui focused pid=<PID>`, `tray-events.log`에 `msg=tui-center … reason=centered` 다음 `msg=tui-focus … reason=focused`
  - 1번 모니터에서 최대화된 창을 다시 열었을 때: 콘솔 `tui center skipped (maximized) pid=<PID>`와 `tui focused pid=<PID>`, `tray-events.log`에 `msg=tui-center-skip … reason=maximized-primary` 다음 `msg=tui-focus … reason=focused`
  - 다른 모니터에서 최대화된 창: `tray-events.log`에 `msg=tui-center … reason=maximized-other-monitor` 다음 `msg=tui-focus … reason=focused`
  - 포커스가 끝내 실패할 때: 콘솔 `WARN tui focus failed pid=<PID>`, `tray-events.log`에 `msg=tui-focus … reason=focus-failed`
  - 창 핸들이 아직 없을 때(`MainWindowHandle=0`): 콘솔 `tui alive but window handle is 0, skip relaunch pid=<PID>`(새 창을 띄우지 않음), `tray-events.log`에 `msg=tui-handle-zero … reason=main-window-handle-zero process=<프로세스명> probe_hwnd=<찾은 핸들 또는 ->` — 프로세스 소유 창이 있으면 `window_class`·`window_title`·`before` 좌표까지 남습니다.
  - 숨은 콘솔(Windows Terminal 호스팅, `window_class=PseudoConsoleWindow` 또는 `visible=false`): 중앙 이동을 건너뛰고 `tray-events.log`에 `msg=tui-center-skip … reason=hidden-console`
  - 오류: 콘솔 `WARN handler=tui-center error=<메시지>` 또는 `WARN handler=tui-focus error=<메시지>`, `tray-events.log`에 `level=error msg=handler-tui-center error=<메시지>`

### 통과

- [ ] 창이 주 모니터 작업 영역 정중앙에 떴고, 두 번째 더블클릭·최소화 복원·다른 모니터에서의 재호출에서도 창이 중복 생성되지 않고 주 모니터 정중앙으로 돌아왔으며, 1번 모니터에서 최대화한 창은 그대로 앞으로 나오고 다른 모니터에서 최대화한 창은 복원되어 주 모니터 정중앙으로 돌아왔습니다. `tmp\logs\tray-events.log`에 `tui-center`/`tui-focus`(또는 실패 사유) 기록이 남았습니다.

### 실패 시 첨부

모니터 전체가 보이는 스크린샷(주 모니터·작업 표시줄 포함), 창 좌표를 읽을 수 있으면 실제 좌표, Windows 디스플레이 배율·모니터 구성·작업 표시줄 위치, `tmp\logs\tray-events.log`의 마지막 `tui-*` 이벤트 줄(콘솔이 보이면 마지막 `silent-hub` 로그 줄도).

## 2. `Nexus` 캡션 신호등 점과 최소화/복원

### 사전 조건

- Nexus 탭을 엽니다(`1` 또는 탭 클릭). 캡션 줄은 VUI 폭 12칸·높이 5줄 이상일 때 그려지므로 100×30 안팎의 창을 권장합니다.
- 실제 MCP 캡션으로 확인할 때는 `pickle@remote-bridge`(remote-mcp)가 실행 중이어야 하고, MCP 클라이언트로 연결·도구 호출·해제를 할 수 있어야 합니다. `tools\silent-hub\tray-config.json`의 remote-mcp 설정에서 캡션을 끄지 않았는지(기본 켜짐) 확인합니다.
- MCP 클라이언트 없이 점 색만 확인할 때는 저장소 루트에서 아래처럼 공용 캡션 파일(`tmp\voice-caption.json`)을 직접 씁니다(TUI가 읽는 것과 같은 계약 `core.write_voice_caption`).

```powershell
python -c 'import sys; sys.path.insert(0, "tools\silent-hub"); import core; core.write_voice_caption("mcp_running", speaker="Pickle", text="pickle_chat_send", seconds=30)'
```

### 실행 절차 — 점 색

1. Nexus 탭에서 캡션이 없을 때는 캡션 줄과 점이 보이지 않는지 확인합니다.
2. **빨간 점(연결)**: MCP 클라이언트를 연결하면 15초 동안 `● <클라이언트> MCP 연결됨`이 보입니다. 또는 `core.write_voice_caption("mcp_connected", speaker="Pickle", seconds=30)`.
3. **빨간 점(실행)**: MCP 도구를 호출하면 30초 동안 `● <클라이언트> MCP 실행 중 · <도구 이름>`이 보입니다. 또는 `core.write_voice_caption("mcp_running", speaker="Pickle", text="pickle_chat_send", seconds=30)`.
4. **회색 점(해제)**: MCP 연결을 끊으면 5초 동안 `● <클라이언트> MCP 연결 해제`가 보입니다. 또는 `core.write_voice_caption("mcp_disconnected", speaker="Pickle", seconds=10)`.
5. **초록 점(그 밖)**: 음성 캡션(듣는 중·답변 재생 중 등)이 초록 점으로 보입니다. 또는 `core.write_voice_caption("listening", speaker="뮤즈", seconds=10)`.
6. 각 캡션은 표시 시간이 지나면 줄과 점이 함께 사라지는지 확인합니다.

### 실행 절차 — 최소화/복원

1. 채팅 입력칸을 클릭하거나 `Enter`·`/`를 누르면 채팅창이 펼쳐지고 제목줄 오른쪽에 `[_]`가 보입니다.
2. `[_]`를 클릭하거나 `Tab`을 누르면 채팅창이 **1줄 바**로 접히고 그 자리에 `[□]`가 보입니다. 하단 1줄 바 제목은 `silent-hub chat · 최소화 ([□] 클릭 복원)`(폭이 좁으면 `silent-hub chat · 최소화`)이고, `silent>` 입력줄과 채팅 본문은 사라지며 VUI가 화면 전체를 씁니다.
3. 캡션이 살아 있는 상태에서 접어도 캡션 줄·점이 그대로 보이는지 확인합니다.
4. 1줄 바의 `[□]`를 클릭하거나 `Tab`을 누르면 채팅창이 펼쳐지고 입력 포커스가 돌아옵니다. 제목줄은 `silent-hub chat`, 입력줄은 `silent> `로 돌아옵니다.
5. VUI 빈 곳을 클릭하면 포커스가 풀리며 다시 1줄 바로 자동으로 접힙니다. 1줄 바(또는 `Enter`·`/`)를 누르면 다시 펼쳐집니다.

### 기대 화면·로그

- 점은 `●` 한 글자로 캡션 문구 앞에 붙고, 색은 단계로 정해집니다: **빨강** = `recording`·`mcp_connected`·`mcp_running`, **회색** = `mcp_disconnected`, **초록** = 그 밖의 캡션 단계(`listening`·`speaking`·`recognized` 등).
- `tmp\voice-caption.json`에 방금 단계의 `stage`·`label`·`tone`·`expires_at`이 기록됩니다(`recording`·MCP 활성/실행 단계의 `tone`은 `recording`). 만료 시각이 지나면 캡션 줄이 사라집니다.
- `recording`·`speaking` 캡션이 살아 있는 동안에는 MCP 캡션이 덮어쓰지 않습니다.

### 통과

- [ ] 빨간 점(MCP 연결·실행), 회색 점(연결 해제), 초록 점(그 밖)이 단계대로 보이고, 최소화 `[□]`와 복원 `[_]` 전환이 양방향으로 동작했다.

### 실패 시 첨부

점 색이 구분되도록 캡처한 전체 터미널 스크린샷, 캡처 시각과 캡션을 띄운 지 걸린 시간(초), `tmp\voice-caption.json` 전문(`stage`·`label`·`tone`·`expires_at` 포함), 현재 테마(`tray-config.json`의 `tui.theme`).

## 3. `M11` 최대화 시 1열로 떨어지던 버그 수정 확인

### 사전 조건

- TUI 창을 최대화하지 않은 상태에서 시작합니다. M11 탭(`9`)의 루트(기본: 저장소 루트)에 항목이 16개 이상 있어야 열 수 비교가 됩니다(저장소 루트 그대로면 충분).

### 실행 절차

1. M11 탭을 엽니다(`9`). 현재 창 크기(열×행)와 열 수를 적습니다.
2. 창을 최대화합니다(제목줄 더블클릭, `Win+↑`, 또는 `Alt+Space` → `X`). 다시 그려질 때까지 잠시 기다리거나 `r`을 누릅니다.
3. 최대화 화면에서 한 열에 나열된 행 수와 전체 열 수를 확인합니다. `←`/`→`(열 이동)와 `↑`/`↓`·`j`/`k`(행 이동)로 커서가 열을 넘나드는지도 봅니다.
4. 창을 이전 크기로 되돌려 열 수가 다시 바뀌는지 비교합니다.

### 기대 화면·로그

- 한 열의 행 수는 최대 15행으로 묶이고, 창이 세로로 길어져도 **1열로 줄지 않습니다**. 남는 가로 폭에 맞춰 2~6열로 늘어납니다(최대 6열). 항목은 열마다 고르게 나뉩니다.
- 예: 78칸×50줄 창에서 항목 21개면 2열(예전에는 1열로 떨어짐), 200칸×50줄에서 항목 40개면 3열, 항목 100개면 6열. 5~6열에서는 칸이 좁아 크기(size) 열을 생략합니다.
- 목록 끝에는 드라이브 버튼 `[-A-] <라벨>`이 붙고, 첫 열은 위에서 아래로 채운 뒤 다음 열로 이어집니다.

### 통과

- [ ] 최대화했을 때도 2열 이상(창 폭에 맞는 열 수)으로 보이고, 한 열이 15행을 넘지 않았다.

### 실패 시 첨부

최대화 상태 M11 전체 화면 스크린샷과 복원 상태 스크린샷, 터미널 열×행 수, 현재 폴더 항목 수, 커서 위치와 열 수.

## 4. `Shift+Tab` / `Tab` / `1`~`9` 상위 탭 전환과 오버레이 차단 (`PR #162`)

### 사전 조건

- TUI를 열고 텍스트 입력·모달이 없는 상태(예: Services 탭 `2`)에서 시작합니다. 탭 순서는 `Nexus` → `Services` → `Storage` → `SSH` → `Tasks` → `Agents` → `Reason` → `Phones` → `M11` → `Macros` → `Settings`이고 활성 탭은 `[ ]`로 강조됩니다.

### 실행 절차 — 정상 전환

1. Services(`2`)에서 `Tab`을 11번 누릅니다: `Services` → `Storage` → `SSH` → `Tasks` → `Agents` → `Reason` → `Phones` → `M11` → `Macros` → `Settings` → `Nexus` → `Services` 순서로 돌아야 합니다.
2. `Shift+Tab`을 누르면 반대 순서로 돕니다.
3. 숫자키 `1`~`9`를 차례로 눌러 앞의 아홉 탭을 바로 엽니다: `1` Nexus, `2` Services, `3` Storage, `4` SSH, `5` Tasks, `6` Agents, `7` Reason, `8` Phones, `9` M11. (`Macros`·`Settings`는 숫자키가 없어 `Tab`·`←`/`→`·탭 클릭으로 갑니다.)
4. M11 탭에서는 `←`/`→`가 그리드 열 이동이고, 탭 전환은 `Shift+←`/`Shift+→`·`Tab`·`Shift+Tab`·숫자키로 합니다.

### 실행 절차 — 입력·오버레이 차단

아래 상태에서는 `Tab`·`Shift+Tab`·`←`/`→`·숫자키가 탭을 바꾸지 않아야 합니다.

1. **Services 필터**: Services에서 `/` → 안내 줄 `필터 입력 중 (Enter 확정 / Esc 해제)`. `2`와 `Tab`을 눌러도 Services에 머물고 `2`가 필터 글자로 들어가 `FILTER /2`가 보입니다. `Esc`로 닫으면 `필터 해제`.
2. **Settings 키 캡처**: Settings에서 `S`/`↓`로 `Prev key` 행을 고르고 `Enter` → `새 키를 누르세요 (Esc 취소)`. `↑`를 누르면 탭이 바뀌지 않고 Settings에 머물며 `prevView = up`으로 저장됩니다. 캡처 중 `Esc`는 취소입니다.
3. **Phones 페어링 입력**: Phones에서 `p` → `페어링: <기본값>_  (host:port 코드 · Enter 실행 · Esc 취소)`. `Tab`·`Shift+Tab`·`→`·`3`을 눌러도 Phones에 머물고 `3`이 입력에 붙습니다(`3_`). `Esc`로 `페어링 취소`.
4. **M11 모달·오버레이**: M11에서 `F1`(도움말, 안내줄 `Help · M11 키 안내 — Esc/F1 닫기`), `Ctrl+I`/`Alt+I`(찾기, `찾기: 글자 입력 (Ctrl-L/n 다음 결과, Esc 지우기)`), `F5`/`c`(복사 대상 경로), `e`(에이전트 프롬프트) 중 하나를 연 뒤 `Tab`·`Shift+Tab`·`Shift+→`·`←`/`→`·`3`을 눌러도 M11에 머뭅니다. `e` 프롬프트에서 `Tab`은 탭 전환이 아니라 에이전트 별칭 순환(`에이전트[a]` → `에이전트[b]`)입니다. `Esc`로 모달을 닫고, 한 번 더 `Esc`를 누르면 Services로 돌아옵니다.
5. **Nexus 입력 포커스**: Nexus 채팅 입력칸을 클릭해 포커스를 준 뒤 `1`, `→`, `q`를 입력하면 탭 전환이나 종료 없이 입력칸에 `1q`가 찍힙니다. 포커스 중 `Tab`은 채팅창 접기/펼치기이며 탭을 바꾸지 않습니다. `Esc`로 Services로 이동합니다. 포커스가 풀린 1줄 바 상태에서는 `Tab`·`Shift+Tab`·`1`~`9`·`q`(Services 복귀)가 다른 탭과 같게 동작합니다.

### 기대 화면·로그

- 정상 전환: 활성 탭이 `[label]`로 바뀌고 상단 탭 바와 하단 상태줄이 그 탭을 가리킵니다.
- 차단 상태: 탭 바는 그대로이고, 위에 적은 입력 안내·모달 문구가 하단 안내 줄에 보입니다. 모달 밖으로 키가 새지 않습니다.

### 통과

- [ ] `Tab`·`Shift+Tab`·`1`~`9`가 순서대로 동작하고, 입력·모달 5종에서 탭이 바뀌지 않았다.

### 실패 시 첨부

실패한 키를 누른 직후 탭 바와 하단 안내 줄이 함께 보이는 스크린샷, 누른 키 순서, 열려 있던 모달·입력 상태, 한/영 입력 상태.

## 5. `Settings` `r` 새로고침과 깨진 설정 크래시 방지 (`PR #164`)

### 사전 조건

- TUI를 열고 Settings 탭으로 갑니다(`Tab` 반복·`→`·탭 클릭).
- 수정 대상은 `tools\silent-hub\tray-config.json`입니다. **먼저 이 파일을 백업**(예: 탐색기에서 복사해 두거나 내용을 메모)하고, 점검이 끝나면 반드시 원래 내용으로 되돌립니다.
- 설정 행은 `Theme`·`Code rain`·`Voice`·`Prev key`·`Next key` 5개이고, 맨 아래 안내 줄은 `W/S·↑/↓·j/k 선택 · Enter/Space 변경 · r 새로고침 · Esc/q Services`입니다.

### 실행 절차

1. **정상 반영**: `tray-config.json`의 `tui.theme`을 다른 테마(`crt-green` → `ega` 또는 `codec`)로, `tui.rain`을 `false`로 바꿔 저장한 뒤 TUI에서 `r`을 누릅니다.
2. **음성·키 바인딩 반영**: `voice.backend`를 `glassist`로, `tui.keybindings`를 `{"prevView": "h", "nextView": "l"}`로 바꿔 저장한 뒤 `r`을 누릅니다.
3. **깨진 JSON**: `tray-config.json` 전체를 `{ broken json` 같은 깨진 내용으로 덮어쓰고 `r`을 누릅니다.
4. **잘못된 값**: 파일을 유효한 JSON으로 되돌린 뒤 `voice.backend`를 `bogus`로 바꿔 저장하고 `r`을 누릅니다.
5. 백업해 둔 파일로 되돌리고 `r`을 눌러 정상 복구되는지 확인합니다.

### 기대 화면·로그

- 1번: 값 목록 아래에 `설정 새로고침`이 보이고 `Theme       ega`(또는 `codec`), `Code rain   OFF`로 바뀝니다.
- 2번: `Voice       glassist`, `Prev key    h`, `Next key    l`로 바뀌고 `설정 새로고침`이 보입니다.
- 3번: TUI가 종료되지 않고 이전 값(예: `Theme       ega`)이 그대로 남은 채 `설정 새로고침 실패: <오류>`가 보입니다. 이후 `Esc`/`q`로 Services에 정상 복귀합니다.
- 4번: 이전 값이 유지되고 `설정 새로고침 실패: unsupported voice.backend: ...`가 보이며 TUI는 살아 있습니다.
- 실패 문구가 길면 창 폭에 맞춰 잘릴 수 있으니 `설정 새로고침 실패` 앞부분이 보이는지 확인합니다.

### 통과

- [ ] 정상 변경은 `r`로 반영되고, 깨진 JSON·잘못된 `voice.backend`에서도 TUI가 종료되지 않고 실패 안내와 이전 값이 유지됐다.

### 실패 시 첨부

`r`을 누른 직후 Settings 화면 전체 스크린샷(값 목록·안내 줄), 실제 파일에 쓴 내용 스니펫(비밀값이 있으면 가림), TUI가 종료됐는지 여부와 종료됐다면 터미널 오류 전문, 파일 복구 여부.

## 6. `Windows Sandbox` OFF 상태에서 `Enter` 기동(수정 확인)과 실패 안내

### 사전 조건

- Windows 기능에서 **Windows Sandbox**가 켜져 있고(재부팅 완료), `devices\desktop\scripts\setup-sandbox.ps1`을 실행해 예약 작업 `Sandbox`와 `tmp\sandbox\open-sandbox.ps1`·`tmp\sandbox\sandbox.wsb`가 준비된 상태입니다.
- 샌드박스 창이 떠 있지 않아야 합니다(떠 있으면 샌드박스 창에서 닫습니다). Services 탭 목록 맨 아래에 `- OFF  Windows Sandbox  꺼짐 · [Enter] 실행` 행이 보입니다.

### 실행 절차

1. Services 탭(`2`)에서 `S`/`↓`(또는 `j`)로 맨 아래 `Windows Sandbox` 행에 커서(`>`)를 옮깁니다.
2. `Enter`를 누릅니다. 안내 줄이 `Windows Sandbox: Processing...`으로 바뀌고 잠시 뒤 결과가 표시됩니다.
3. 샌드박스 창이 실제로 열리고, Services 행이 `* OK   Windows Sandbox  실행 중 · PID <PID> · [Enter] 이미 실행 중`으로 바뀌는지 확인합니다.
4. 샌드박스가 실행 중인 상태에서 `Enter`를 한 번 더 누릅니다.
5. **실패 안내 확인(선택)**: 기동할 수 없는 상태(예: Windows Sandbox 기능을 끈 상태, 또는 `tmp\sandbox\open-sandbox.ps1`·`sandbox.wsb`가 없는 상태)에서 `Enter`를 눌러 봅니다. TUI가 죽지 않고 안내 줄에 실패 문구가 보이는지 확인합니다. 실제 기능을 끄는 시험이 부담되면 1~4번만 하고 5번은 미검증으로 적어 둡니다.

### 기대 화면·로그

- 2~3번: `Windows Sandbox: started`가 보이고 샌드박스 창이 열립니다. 예약 작업 `Sandbox` 시작이 권한 거부 등으로 실패하면 같은 런처(`tmp\sandbox\open-sandbox.ps1`)를 숨김 창으로 직접 실행해 열고, 둘 다 실패할 때만 실패로 처리합니다. 성공하면 서비스 상태를 다시 읽어 행이 `실행 중`으로 바뀝니다.
- 4번: 새 창이 하나 더 생기지 않고 `Windows Sandbox: already-running`이 보입니다.
- 5번: 실패하면 `Windows Sandbox: failed: 샌드박스 실행 실패: <예약 작업 오류> / 런처 실행 실패: <런처 오류>` 형식으로 안내 줄에 보이고 TUI는 계속 동작합니다. 런처 파일이 없을 때는 `<런처 오류>`에 `샌드박스 런처를 찾을 수 없습니다 (tmp\sandbox\open-sandbox.ps1).`가 들어갑니다. Windows Sandbox 기능 자체가 꺼져 창이 뜨지 않는데도 아무 안내가 없으면 실패로 기록합니다(실제 표시 문구를 첨부).

### 통과

- [ ] OFF 행에서 `Enter`로 샌드박스가 열리고 실행 중 재입력은 `already-running`으로 안내되며, 기동 불가 상황에서는 TUI가 살아 있고 실패 안내가 보였다(5번은 시험한 경우에만 체크).

### 실패 시 첨부

Enter 직후 Services 화면 스크린샷(행 상태·안내 줄), `Get-ScheduledTask -TaskName Sandbox | Format-List TaskName,State` 출력, `Test-Path tmp\sandbox\open-sandbox.ps1`·`Test-Path tmp\sandbox\sandbox.wsb` 결과, Windows Sandbox 기능 상태(`Get-WindowsOptionalFeature -Online -FeatureName Containers-DisposableClientVM | Select State`), 샌드박스 창 유무.

## 7. `Phones` `p`키 — 마지막 페어링 주소 미리 채우기(코드는 미저장, `PR #159`)

### 사전 조건

- Phones 탭(`8`)에 들어갑니다. 안드로이드 폰의 무선 디버깅(같은 Wi‑Fi, 페어링 코드 표시)과 `adb`가 준비되어야 실제 페어링까지 확인할 수 있습니다.
- 페어링 **6자리 코드는 화면 입력 중에만 보이고 저장·로그·보고서에 남기지 않습니다.** 스크린샷은 `Enter`를 눌러 입력이 지워진 뒤에 찍습니다.
- 이전 성공 기록은 `tmp\scrcpy-pair.json`에 있습니다. 없으면 첫 시험에서 비어 있는 것으로 시작합니다.

### 실행 절차

1. Phones 탭 안내 줄에 `[Space] 선택  [Enter] 연결  [A] 전체 연결  [P] 페어링  [R] 새로고침`이 보이는지 확인합니다.
2. `p`를 누릅니다. 안내 줄이 `페어링: <기본값>_  (host:port 코드 · Enter 실행 · Esc 취소)`로 바뀝니다. 이전 성공 기록이 있으면 `<기본값>`이 그 `host:port`뿐이고 6자리 코드는 들어 있지 않아야 합니다(기록이 없으면 비어 있음).
3. 폰 화면에 보이는 `host:port`와 6자리 코드를 입력합니다(기본값이 맞으면 한 칸 띄우고 코드만 이어서 입력). `Enter`를 누릅니다.
4. 결과 안내가 `페어링 중...` → `페어링됨: <host:port>`(성공) 또는 실패 사유(코드가 `***`로 가려짐)로 바뀌는지 확인합니다.
5. 성공 후 저장소의 `tmp\scrcpy-pair.json`을 열어 `{"lastPairTarget": "<host:port>"}`만 있고 6자리 코드가 없는지 확인합니다.
6. 다시 `p`를 눌렀을 때(같은 세션)와 TUI를 다시 열었을 때 모두 마지막 성공 `host:port`가 미리 채워져 있고 코드는 비어 있는지 확인합니다. 일부러 실패한 페어링 뒤에는 이전 성공 주소가 지워지지 않는지도 봅니다.
7. 입력 중 `Esc`를 누르면 `페어링 취소`가 보이고, 입력 모드에서는 `Tab`·`Shift+Tab`·숫자키가 탭을 바꾸지 않습니다(4번 항목과 함께 확인).

### 기대 화면·로그

- 입력 안내: `페어링: <host:port>_  (host:port 코드 · Enter 실행 · Esc 취소)`(미리 채운 값 뒤에 커서 `_`).
- 진행·성공: `페어링 중...` → `페어링됨: <host:port>`.
- 실패: `adb pair` 오류 문구가 안내 줄에 보이고, 출력에 섞인 6자리 코드는 `***`로 가려집니다.
- 상태 파일: `tmp\scrcpy-pair.json`에는 `lastPairTarget`(host:port)만 저장됩니다. 어느 파일·화면·로그에도 6자리 코드가 남지 않습니다.
- 취소: `페어링 취소`.

### 통과

- [ ] `p`를 누르면 마지막 성공 `host:port`만 미리 채워지고 코드는 비어 있으며, 성공 후 `tmp\scrcpy-pair.json`에 host:port만 저장됐다.

### 실패 시 첨부

`Enter` 직후 입력이 지워진 Phones 화면 스크린샷(미리 채운 값·결과 줄), `tmp\scrcpy-pair.json` 내용(코드가 없는지 확인), `adb` 설치·폰 무선 디버깅 상태, 실패한 경우 가려진 오류 문구와 `host:port`(사설 IP는 보고서에서 가려도 됨), 재현 전후의 `lastPairTarget` 값.
