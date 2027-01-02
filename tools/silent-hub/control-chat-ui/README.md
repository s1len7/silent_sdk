# control-chat-ui

Windows 데스크톱 채팅 앱(`Pickle`, `Muse`, `ChatGPT`, `Claude` 등)을 **전송 방식(`backends/`) × 앱 설정(`profiles/`)**으로 분리해 붙이는 공통 UI 자동화(UIA) MCP 서버 및 CLI다. 새 앱은 `profiles/<이름>.json` 1개만 추가하면 된다.

## 구조

- `server.py`: 공통 MCP·CLI·프로필 로더
- `control_chat_ui.ps1`: 프로필 기반 통합 워커 (`uia_patterns` 비포커스 + `legacy`)
- [`backends/`](backends/README.md): 전송 방식별 워커 (`legacy_focus.ps1` — 기존 `Pickle` 세션 워커, `muse_cli.py` — 헤드리스 `muse-cli` 백엔드)
- `profiles/`: 앱별 셀렉터·규칙 JSON (`muse.json`, `pickle.json`, `kakao.json`)
- `agent_aliases.py`: 창 제목 별칭 정본(`config/agent-aliases.json`) 로더. 한·영 이름(`Pickle`/`피클` 등) 매칭에만 쓴다
- `backends/kakao_win32.py`: 카카오톡 전용 읽기 전용 백엔드 (agent-kakao MIT 기반, 출처는 파일 머리말)
- `window_probe.py`: 창 캡션(제목) 조회·검색 크로스플랫폼 어댑터
- `caption_posix.py`: POSIX 데스크톱용 공용 캡션 오버레이(`tmp/voice-caption.json` 계약)

## 크로스플랫폼 창 탐지·캡션 어댑터

`window_probe.py`는 창 제목으로 대상을 찾는 단일 API를 제공합니다: `list_windows()`, `find_window_by_caption(pattern)`, `platform_backend()`.

| OS | 백엔드 | 창 목록·이름 매칭 |
| --- | --- | --- |
| Windows | PowerShell/Win32 | 기존 `Get-Process` `MainWindowTitle` 경로 그대로(동작 변경 없음) |
| macOS | `osascript` | System Events로 창 목록 조회. Accessibility 권한이 없으면 빈 목록 |
| Linux | `wmctrl -lp` → `xdotool search` → AT-SPI(`pyatspi`) | 도구·데스크톱 세션이 없으면 빈 목록 |

- 외부 실행은 모두 `shell=False` argv와 타임아웃을 쓰며, 도구나 권한이 없어도 예외를 내지 않습니다.
- `server.py`는 Windows가 아닌 OS에서 `status`를 `window_probe` 캡션 탐색으로 응답하고, 나머지 UI 자동화 동작(`inspect`·`read`·`send`·`voice`)은 "only available on Windows" 안내와 `platform_unsupported` 오류 코드로 돌아갑니다. Windows에서는 기존 UIA 워커 경로가 100% 그대로입니다.
- 음성·MCP 공용 캡션 오버레이는 Windows에서 기존 `caption.ps1`을 쓰고, POSIX에서는 같은 `tmp/voice-caption.json`을 읽는 `caption_posix.py`(tkinter)를 `core.spawn_caption_window()`가 띄웁니다.
- Windows·macOS·Linux 살아 있는 GUI 실기 검증 상태: Windows 기존 경로는 유지·회귀 테스트 완료, macOS/Linux 백엔드는 모의 출력 단위 테스트만 완료되어 **실기 미검증**입니다(실제 데스크톱 세션·권한 필요).

## 지원 프로필 (`profiles/`)

| 프로필 | 대상 앱 | 비고 |
| --- | --- | --- |
| `pickle` | `Pickle.Desktop` MSIX (`PickleWindows`) | Pickle 셀렉터 (포커스+클립보드 레거시 백엔드) |
| `muse` | `Facebook.Muse` MSIX (`Muse.Root`, WebView2) | `webview2` 자식 프로세스 렌더 호스트 UIA + `uia_patterns` 비포커스 전송 |
| `kakao` | 카카오톡 PC (`KakaoTalk`) | 읽기 전용. `backend: kakao_win32`, `send_enabled: false`. 방은 `rooms` 허용 목록(별칭+정확한 제목)만 읽는다 |

새 앱(예: `chatgpt.json`, `claude.json`)을 추가할 때는 `profiles/<이름>.json` 파일 1개만 만들면 된다. 창 제목으로 창을 찾을 때(프로세스 이름·설치 경로·`window_title_regex`로 못 찾았을 때)는 `config/agent-aliases.json`에서 프로필 이름의 한·영 별칭을 읽어 매칭하므로, 새 프로필을 추가하면 그 이름의 별칭도 레지스트리에 등록한다.

## 플랜 B: 헤드리스 muse-cli 백엔드

기본값은 기존 앱 UI 자동화(`--backend ui`) 그대로다. `--profile muse`에서만 선택적으로 헤드리스 `muse-cli` 백엔드를 쓸 수 있다.

- **흐름 한 줄**: **muse-cli가 설치·인증 정상(available)이면 `muse-cli`, 아니면(미설치·쿠키 만료/인증 실패·미지원 액션) 로그 1줄을 남기고 기존 `ui` 백엔드로 안전 폴백**한다(`auto`).
- 외부 도구: `muse-cli` — muse.ai 개인 에이전트용 비공식 터미널 클라이언트. 공식 웹사이트 <https://muse-cli-web.web.app>, GitHub [nikships/muse-cli](https://github.com/nikships/muse-cli), 라이선스 **MIT**(PyPI `muse-cli`).
- 선택 방법: `--backend ui|muse-cli|auto`(CLI·MCP 공용) 또는 환경변수 `SILENT_MUSE_BACKEND`(같은 값, 기본 `ui`). 우선순위는 `--backend` > `SILENT_MUSE_BACKEND` > `ui`이며 `ui`는 기존 동작을 100% 그대로 둔다.
- 지원 액션: `status`, `list-rooms`, `select-room`, `read`, `send`, `ask`가 창 포커스·클립보드 없이 헤드리스로 동작한다. `inspect`·`voice`는 지원하지 않으며 명시 `muse-cli` 모드에서는 `muse_cli_unsupported_action` 오류, `auto`에서는 UI 폴백한다.
- 선결 조건(실기): `devices/desktop/scripts/setup-muse-cli.ps1`(또는 업스트림 설치 스크립트)로 설치한 뒤 한 번 로그인해야 한다. Firefox에서 <https://muse.ai/>에 로그인한 뒤 `muse-cli auth export`(또는 `--browser firefox`)를 실행하고 `muse-cli status`로 확인한다. 미설치·쿠키 만료 시 오류 메시지에 같은 안내가 담긴다.
- 안전 호출: 모든 외부 호출은 `shell=False` argv, UTF-8 고정, `MUSE_NO_UPDATE_CHECK=1` 주입, 에이전트 타임아웃 `60s`를 쓴다. `auto`의 가용성 확인은 `10s` 짧은 타임아웃과 `60s` 파일 캐시(시스템 임시 폴더 아래 `control-chat-ui/muse-cli-availability.json`)로 로그인이 만료된 환경에서도 UI 폴백이 빠르게 일어나게 한다. `send` 타임아웃은 `wait`+30초(최소 60초)다.
- 방 선택: `select-room`은 `muse-cli threads`의 `session_id`/제목을 검증해 활성 스레드를 시스템 임시 폴더 아래 `control-chat-ui/muse-cli-active.json`에 기억하고, 이후 `read`/`send`는 선택된 스레드에 `--thread`를 붙인다(`__main__`은 메인 채팅).
- 실기 검증: 실계정·쿠키가 없는 Linux 환경에서는 모의 subprocess 단위 테스트만 검증했으며 실제 muse.ai 계정 라이브 송수신은 **미검증**이다.

## 도구

| 도구 | 하는 일 |
| --- | --- |
| `chat_status` | 패키지 설치 여부, 실행 창 제목/PID, 한도 상태, 전송 가능 여부 |
| `chat_inspect` | 창 UIA 컨트롤 요약 덤프 (최대 150개, 셀렉터 검증용) |
| `chat_read` | 최근 채팅 텍스트 행 `count`개 읽기 (1~50, 기본 10) |
| `chat_list_rooms` | 사이드바 방 목록 조회 (프로필 `rooms.button_name_regex`, muse 적용) |
| `chat_select_room` | 방 제목으로 전환 (`InvokePattern`, 비포커스) |
| `chat_send` | 메시지 전송 후 화면 확인 (창 포커스·클립보드 덮어쓰기 주의) |

워커 호출은 시스템 임시 폴더의 `control-chat-ui/`에 요청(`req-*.json`)·결과(`res-*.json`)·런처(`launch-*.vbs`)를 만들고 성공·타임아웃 모두 끝나면 지운다. 남은 파일은 24시간이 지난 뒤 다음 호출 때 정리한다.

## 사용법

```powershell
# CLI 모드 (remote-mcp /mcp 화이트리스트에서 호출)
python tools/silent-hub/control-chat-ui/server.py --cli profiles
python tools/silent-hub/control-chat-ui/server.py --cli status --profile muse
python tools/silent-hub/control-chat-ui/server.py --cli inspect --profile muse --limit 60
python tools/silent-hub/control-chat-ui/server.py --cli read --profile muse --count 10
python tools/silent-hub/control-chat-ui/server.py --cli send --profile muse --text "hello"
python tools/silent-hub/control-chat-ui/server.py --cli voice --profile muse
python tools/silent-hub/control-chat-ui/server.py --cli voice --profile pickle

웨이크워드로 음성인식 바로 켜기 (`wakeword.py`, openWakeWord):

```powershell
uv run tools/silent-hub/control-chat-ui/wakeword.py --profile muse
uv run tools/silent-hub/control-chat-ui/wakeword.py --profile pickle --model ok_nabu --threshold 0.5
uv run tools/silent-hub/control-chat-ui/wakeword.py --profile muse --wav sample.wav --dry-run
```

마이크로 호출어(기본 `ok_nabu`, "오케이 나부")를 듣다가 감지되면 위 `voice` 액션을 실행해
대상 앱의 받아쓰기를 켠다. 모델은 openWakeWord 내장 이름이나 직접 학습한
`.onnx` 경로를 쓴다. 한국어 호출어 모델은 내장돼 있지 않다.
python tools/silent-hub/control-chat-ui/server.py --cli list-rooms --profile muse
python tools/silent-hub/control-chat-ui/server.py --cli select-room --profile muse --room silent-sdk
# 플랜 B 헤드리스 muse-cli 백엔드 (기본값 ui는 위 예시와 동일)
python tools/silent-hub/control-chat-ui/server.py --cli status --profile muse --backend auto
python tools/silent-hub/control-chat-ui/server.py --cli read --profile muse --count 5 --backend muse-cli
python tools/silent-hub/control-chat-ui/server.py --cli send --profile muse --text "hello" --backend auto
python tools/silent-hub/control-chat-ui/server.py --cli status --profile kakao
python tools/silent-hub/control-chat-ui/server.py --cli read --profile kakao
python tools/silent-hub/control-chat-ui/server.py --cli read --profile kakao --room kb --count 5
```

## 등록 예시 (로컬 stdio MCP)

```json
{
  "mcpServers": {
    "control-chat-ui": {
      "command": "python",
      "args": ["tools/silent-hub/control-chat-ui/server.py", "--profile", "muse"]
    }
  }
}
```

## 주의

- 아래 주의사항과 UIA 셀렉터·전송 동작은 Windows UI Automation 기준입니다. 다른 OS는 창 제목 탐지(`window_probe.py`)까지만 제공합니다.
호출 규칙(포커스·클립보드 주의, `desktop` 사용 중 호출 금지, 프로필 수정 범위)은 [control-chat-ui 스킬](../../../.agents/skills/control-chat-ui/SKILL.md)에 있다.

- **기본 전송 경로(`send_mode` 미지정 프로필)**: 창을 앞으로 가져와 포커스하고 클립보드를 덮는 방식이다 (`ShowWindow(hWnd, 9)` + `SetForegroundWindow` + `SendKeys`).
- **비포커스 대안**: 최소화 해제는 `ShowWindow(hWnd, 4)`(`SW_SHOWNOACTIVATE`)로 포커스 없이 시도할 수 있고, 프로필에 `"send_mode": "uia_patterns"`를 두면 `ValuePattern.SetValue`·`InvokePattern.Invoke`로 포커스·클립보드 없이 전송한다 (`muse` 적용, 앱별 지원 여부는 `inspect` 실측 필요). 최소화 상태의 WebView2는 `Invoke`를 무시하므로 `uia_patterns` 전송은 먼저 `ShowWindow(hWnd, 4)`로 활성화 없이 창을 복원한다.
- **WebView2(Composition) 앱**: `profiles/<이름>.json`에 `"webview2": true`를 두면 앱의 자식 `msedgewebview2.exe` 프로세스가 소유한 숨은 `Chrome_RenderWidgetHostHWND`를 찾아 `WM_GETOBJECT`로 UIA 트리를 읽는다. `--force-renderer-accessibility`나 `--remote-debugging-port`(CDP)는 필요 없다.
- **비포커스 전송(`send_mode: "uia_patterns"`)**: 입력란 `ValuePattern.SetValue`와 전송 버튼 `InvokePattern.Invoke`로 창 포커스·클립보드·마우스 좌표를 쓰지 않고 전송한다 (`muse` 프로필 적용). WebView2 UIA는 `SetValue` 한 호출이 한 박자 늦게 반영되므로 입력·복원 모두 같은 값을 두 번 호출해 반영하고, 입력 직후 재렌더로 DOM 노드가 교체될 수 있어 전송 버튼을 `Invoke` 직전에 한 번 더 조회한다. 전송 준비 실패는 `input value mismatch`·`send button missing`·`send button not enabled`·`send button not invokable`로 구분해 반환하고, 기존 초안이 있으면 실패 후 원래 값으로 복원한다. 채팅 행은 `chat_row.name_regex`로 고르고 `strip_prefix_regex`로 화자 접두사를 뺄 수 있다. 접두사 없는 최신 말풍선·구성 요소 메시지는 `chat_row.group_rules`의 `class_regex`(선택: `require_button_name_regex`로 메시지 그룹 확인, `exclude_text_regex`로 라벨·토큰 표시 제외)로 읽는다. 기존 프로필은 기본 포커스·클립보드 경로를 유지한다.
- 앱 업데이트로 UIA 구조가 바뀔 수 있다. `inspect`는 실제 컨트롤을 덤프해 프로필(`profiles/<이름>.json`) 셀렉터를 확인하는 도구다.
- **전송 진단(`diagnostics`)**: `chat_send` 결과에 단계별 진단 배열이 함께 온다 (창·입력란·버튼 발견, 패턴 목록, 포그라운드·포커스, 붙여넣기 후 입력란 일치, 전송 동작, 검증 결과, 클립보드 복원). 본문은 남기지 않고 길이·해시만 기록한다. 레거시 경로는 창을 포그라운드로 못 가져오면 붙여넣기 전에 중단하고, 붙여넣기가 입력란에 닿지 않으면 전송 버튼을 누르지 않고 중단한다. `Pickle` 입력란(`RichEditBox`)은 `Text`·`ScrollItem` 패턴만 있어 비포커스 전송이 불가능하고 레거시 경로만 쓸 수 있다 (2026-12-27 실측).

## 뮤즈 음성 토글 매크로 (`muse-voice-toggle.ps1`)

Windows에서 뮤즈 앱의 음성 녹음과 전송을 한 스크립트로 토글하는 실행 도우미입니다. 트레이 전역 단축키 `Ctrl+Alt+M`으로 실행하거나 스크립트를 직접 실행합니다.

- **1회차(`idle` → `recording`)**: 뮤즈 앱을 찾아 없으면 실행하고, 최소화 창은 복원(`SW_RESTORE`)한 뒤 1번 메인모니터 `WorkingArea` 정중앙으로 옮기고 전면으로 가져온 다음, 음성 녹음(마이크) 버튼을 UIAutomation으로 클릭합니다.
- **2회차(`recording` → `idle`)**: 녹음 종료 버튼(또는 `stopReclickMic`일 때 마이크 버튼)을 클릭하고, 전송 버튼이 활성화될 때까지 짧게 기다린 뒤 전송 버튼을 클릭합니다. 전송 버튼 기본 셀렉터는 `AutomationId = "trailing"`(`backends/legacy_focus.ps1`이 전송할 때 누르는 컨트롤과 같음)입니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/silent-hub/control-chat-ui/muse-voice-toggle.ps1 -Action toggle
powershell -NoProfile -ExecutionPolicy Bypass -File tools/silent-hub/control-chat-ui/muse-voice-toggle.ps1 -Action status
powershell -NoProfile -ExecutionPolicy Bypass -File tools/silent-hub/control-chat-ui/muse-voice-toggle.ps1 -Action inspect
```

| Action | 동작 |
| --- | --- |
| `-Action toggle` (기본) | 유효 상태가 `recording`이면 `stop`, 아니면 `start` |
| `-Action start` | 뮤즈 실행/복원/중앙 이동/전면 표시 후 마이크 버튼 클릭, 상태를 `recording`으로 저장 |
| `-Action stop` | 녹음 종료 버튼 클릭 → 전송 버튼 활성 대기 → 전송 클릭, 상태를 `idle`로 저장 |
| `-Action inspect` | 실행 중인 뮤즈 창의 보이는 `Button` 컨트롤을 `AutomationId`·`Name`·`HelpText`·`BoundingRectangle` 표로 출력 |
| `-Action status` | 상태 파일을 읽어 유효 상태 JSON 출력(창은 건드리지 않음) |

- **상태 파일**: `tmp/muse-voice-state.json`(저장 시 같은 폴더 임시 파일 `"$Path.$PID.tmp"`에 쓰고 `Move-Item -Force`로 교체). `recording`이 `stateTtlSeconds`(기본 120초)보다 오래되면 자동으로 만료해 `idle`로 봅니다. 실패 시에는 진행 단계에 맞는 안전한 상태(`start`는 마이크 클릭 전이면 `idle`, `stop`은 녹음 종료 클릭 뒤면 `idle`)로 되돌리고 `lastError`를 남기며, `hub-errors.ps1`의 공유 오류 저장소(`source = muse-voice-toggle`)와 `tmp/logs/muse-voice-toggle.log`에 기록합니다.
- **셀렉터 오버라이드**: `tmp/muse-voice-config.json`(git 추적 제외)에 아래 형식으로 둡니다. 파일이 없으면 마이크 후보 탐색과 기본 전송 버튼(`^trailing$`)만 씁니다. 셀렉터 필드는 `profiles/<이름>.json`과 같이 `automation_id_regex`·`name_regex`·`help_text_regex` 정규식이고, 지정한 필드 중 하나라도 맞는 보이는(`BoundingRectangle` 크기 > 0) `Button`을 후보로 셉니다. 0개이거나 2개 이상이면 추측 클릭하지 않고 오류로 멈추며 `-Action inspect`를 안내합니다.

```json
{
  "micButton": { "automation_id_regex": "", "name_regex": "" },
  "stopButton": { "automation_id_regex": "", "name_regex": "" },
  "stopReclickMic": false,
  "sendButton": { "automation_id_regex": "^trailing$" },
  "stateTtlSeconds": 120
}
```

- `micButton`을 비우면 보이는 `Button`의 `AutomationId`·`Name`·`HelpText`에서 `mic`·`마이크`·`voice`·`음성`·`record`·`녹음` 후보를 찾습니다. 후보가 정확히 1개일 때만 클릭합니다.
- `stopButton`을 비우면 `stopReclickMic: true`일 때만 마이크 버튼을 다시 클릭합니다. 둘 다 없으면 오류로 멈춥니다.
- `sendButton` 기본값은 `^trailing$`입니다. `stopSettleMs`(기본 500)·`stopWaitTimeoutMs`(기본 5000)·`buttonWaitTimeoutMs`(기본 3000)·`windowWaitTimeoutMs`(기본 20000)·`pollIntervalMs`(기본 150)도 바꿀 수 있습니다.
- **버튼 ID 확정**: 뮤즈 앱을 연 상태에서 `-Action inspect`를 실행해 표의 `AutomationId`/`Name`/`HelpText`를 보고 `micButton`·`stopButton`을 확정합니다. 프로필의 `voice_button`(`^메시지 받아쓰기$`)은 받아쓰기 버튼용 확인값이며 음성 메시지 녹음 버튼은 `-Action inspect`로 실측해야 합니다. Windows 실기 확인은 별도 이슈에서 추적합니다.
- **전역 단축키**: `tray-status.ps1`이 `Ctrl+Alt+M`(숨김 메시지 창 id 2)을 등록해 `-Action toggle`을 숨김 자식 PowerShell로 실행합니다. 트레이 실행 중 중복 입력은 `muse-voice-skip`으로 건너뛰고, 실패·시간 초과는 `Show-TrayNotice`로 알리고 `source = muse-voice-toggle` 오류 항목으로 남깁니다. `macros.example.json`의 `muse-voice-toggle` 엔트리도 `ctrl+alt+m`을 누릅니다.

## 카카오톡 프로필 주의

- 카카오톡은 UIA 컨트롤 트리를 주지 않아 전용 백엔드(`backends/kakao_win32.py`)를 쓴다. 채팅 목록 검색으로 방을 열고, Ctrl+A·Ctrl+C 복사 텍스트를 파싱한다. 방을 열면 읽음 처리된다.
- 읽기 전용이다. `chat_send`는 서버와 백엔드 양쪽에서 거부한다.
- `chat_read`에 `room`(별칭 또는 정확한 제목)을 주면 그 방을 읽고, 비우면 허용 목록과 열린 방 목록을 반환한다. 허용 목록에 없는 방은 읽지 않는다.
- 방 열기는 카카오톡 창을 앞으로 가져온다.
- 카카오톡 26.11 기준(입력칸 클래스 `Edit`, 칩 바 위치 변동 대응). 앱 업데이트로 깨지면 `chat_inspect`로 자식 창 클래스를 확인한다.


에이전트 답변을 음성으로 듣기 (`speak.py`, 기본 Edge SunHi 여성 음성, `--engine piper`로 오프라인 Piper 호환):

```powershell
uv run tools/silent-hub/control-chat-ui/speak.py "작업이 끝났습니다"
echo "작업이 끝났습니다" | uv run tools/silent-hub/control-chat-ui/speak.py
uv run tools/silent-hub/control-chat-ui/speak.py --wav out.wav "작업이 끝났습니다"
```

Piper 한국어 음성 모델(`ko_KR-kss-medium`, 약 63MB)은 처음 한 번 내려받아
`tools/silent-hub/control-chat-ui/models/`에 둔다. Edge 엔진은 온라인 합성이다.

- Edge 합성은 15초(`EDGE_TTS_TIMEOUT_SECONDS`) 안에 끝나지 않으면 시간 초과로 실패한다.
- Edge 합성이 실패하거나 무음만 나오면 `models/`에 Piper 모델 파일 두 개(`.onnx`·`.onnx.json`)가 **이미 있을 때만** 로컬 Piper로 대신 합성한다. 모델 내려받기는 폴백에서 시작하지 않으므로 오프라인 실패가 큰 다운로드로 멈추지 않는다.
- 재생(`sd.play`/`sd.wait`)은 예외로 끊겨도 `sd.stop()`으로 장치를 정리한다.

## 빌트인 음성 파이프라인 안정성

- **중단 발화**: STT 결과가 `취소`·`그만`·`중지`·`멈춰`·`스톱`·`cancel`·`stop`·`never mind` 등 중단 문구이면(공백·구두점·대소문자 무시) 요청을 보내지 않고 `cancelled`(취소했습니다) 캡션을 3초 띄운다.
- **인식문 정리**: SenseVoice 특수 토큰(`<|ko|>` 등)과 제어문자를 지우고 공백을 한 줄로 접는다. 문장부호·기호만 있고 글자·숫자가 없는 잡음 결과는 빈 인식문(`uncertain`)으로 본다.
- **STT 길이 제한**: 한 번에 전사하는 오디오는 `MAX_TRANSCRIBE_SECONDS`(60초)로 자르고 `truncated: true`를 남긴다. 모델 파일 누락·`sherpa-onnx` 미설치·모델 로드 실패는 원인을 담은 오류로 알린다.
- **마이크 오류·종료**: 마이크를 열지 못하거나 읽는 중 예외가 나면 `mic stream failed`/`mic read failed` 로그와 `error` 캡션을 남기고 종료하며, 종료 시 `voice-state.txt`를 `IDLE`로 되돌린다. Ctrl+C도 정상 종료(코드 0)한다.
- **쿨다운**: 쿨다운 판정은 모노토닉 시계를 쓰고 첫 감지는 항상 허용한다. `--threshold`·`--vad-threshold`는 0~1, `--cooldown`은 0 이상만 받는다.
- **TTS 실패**: 재생이 실패하면 리스너를 끊지 않고 `error` 캡션을 6초 띄운다. 재생이 끝나 캡션을 지우면 `voice-diagnostics.json`의 `stage`도 비운다(재생 후 `speaking`이 남지 않음).

## 동작 테스트 기록

| 앱 | 테스트한 버전 | 테스트 일시 | 확인한 기능 |
|---|---|---|---|
| Muse (`Facebook.Muse`) | 7.19.0.0 | 2026-12-29 | status, inspect, read, voice(받아쓰기 켜기), 웨이크워드 감지 후 받아쓰기 |
| Pickle (`Pickle.Desktop`) | 2026.1225.2347.0 | 2026-12-29 | status(한도·최소화·로그인 상태), inspect, voice 버튼 감지(한도 중 비활성 차단), 웨이크워드 TTS 안내 |
| 카카오톡 | 26.11.0.5380 | 2026-12-29 | status(최소화·로그인 상태), 방 목록, 읽기 전용 거부 |

표 갱신 기준은 [control-chat-ui 스킬](../../../.agents/skills/control-chat-ui/SKILL.md)에 있다.

## 음성 캡션(윈도우 오버레이·TUI 공통)

웨이크워드 진행 단계는 `wakeword.py`의 `set_stage(stage, speaker, text, seconds)`가
`core.py`의 캡션 계약으로 `tmp/voice-caption.json`에 원자적으로 쓴다. 윈도우 하단
오버레이(`caption.ps1 -StatePath`)와 TUI Nexus 내부 캡션(`tui.render_nexus_frame`)은
같은 파일의 `label`·`tone`·`expires_at`을 읽어 문구·점 색(녹음 중만 빨강)·표시 시간이
같다. 문구·최대 길이(64자)·단계별 표시 시간·줄바꿈 정규화는 `core.py` 한 곳에만 둔다.
단계는 `listening`·`recording`·`recognizing`·`asking`·`speaking`·`no_speech`·
`uncertain`·`no_reply`·`cancelled`·`unavailable`·`error`이고, `asking`/`speaking`/`recognized`는
인식된 말을 캡션 뒤에 덧붙인다. TTS 재생이 끝나면 두 화면의 캡션을 함께 지운다.
윈도우 오버레이 실행은 `core.spawn_caption_window()`·`core.stop_caption_window()`
공용 헬퍼가 맡는다. 오버레이는 한 프로세스가 `tmp/voice-caption.json`을 150ms 간격으로
감시하며 문구·점 색을 바꾸고 만료되면 숨는다(부모 PID가 끝나면 종료). PID 파일
`tmp/voice-caption.pid`(MCP 캡션 `remote-mcp/mcp_caption.py`와 공유) mtime을 1초마다
하트비트로 갱신해, `spawn_caption_window()`가 살아 있는 오버레이를 새로 띄우지 않고
재사용한다. MCP 캡션의 경과 시간은 `mcp_caption.py`가 1초마다 문구를 다시 써서 갱신한다.

## 웨이크워드 답변 인지 흐름

답변 인지는 폴링과 별개로 프로필 `reply_signal_glob` 파일
(뮤즈: `%LOCALAPPDATA%/Packages/Facebook.Muse_*/LocalState/HatchEmbedDurableCache/chat-main-transcript.bin`)의
변경(mtime·크기)을 신호로 쓴다. 내용은 읽지 않는다. 신호가 오면 `read`를 한 번만 돌려
새 답인지 확인하고, 10초 동안 신호가 없으면 기존 폴링으로 복귀한다.
이 신호 파일은 메인 대화 전용이다. 2026-12-30 실기 시험에서 사이드 채팅 전송·답장으로는
갱신되지 않아, 사이드 채팅 답변 인지는 폴링 폴백으로 동작한다.

```mermaid
sequenceDiagram
    participant U as 사용자
    participant W as wakeword.py
    participant C as caption.ps1 + voice-caption.json
    participant S as server.py chat_ask
    participant A as 뮤즈 앱
    participant F as transcript 캐시 파일
    participant T as speak.py TTS

    U->>W: "오케이 나부" 발화
    W->>C: 단계 listening · 캡션 "뮤즈 듣는 중"
    W->>S: chat_status 확인
    S->>A: UIA 상태 조회
    A-->>S: 대화 가능
    W->>C: 단계 recording · 캡션 "뮤즈 녹음 중"
    W->>C: 단계 recognizing · 캡션 "뮤즈 인식 중"
    W->>C: 단계 asking · 캡션 "뮤즈 답변 대기 중 · 인식문"
    W->>S: chat_ask 테스트 메시지 전송
    S->>A: 메시지 입력·전송
    S->>F: 신호 파일 서명 기록 (mtime·크기)
    A-->>F: 답 도착 시 캐시 파일 갱신
    F-->>S: 변경 감지 (0.2초 간격 확인)
    Note over S: 10초 무신호면 폴링 폴백
    S->>A: read 1회로 새 답 확인
    A-->>S: 답변 텍스트
    S-->>W: reply 반환
    W->>C: 단계 speaking · 캡션 "뮤즈 답변 재생 중 · 인식문"
    W->>T: 답변 TTS 재생
    T-->>U: 음성 출력
```

### 메인 방과 사이드 방 차이

기본값은 메인 방 채팅이다. 프로필 설정 `chat_room.mode`가 `main`(기본)이면
웨이크워드 트리거 때 `__main__`을 선택해 기본 채팅으로 돌아가고, 답변 인지는
transcript 파일 신호를 쓴다. `mode`가 `side`이고 `side_room`에 방 제목이 있으면
그 사이드 방을 선택한다. 사이드 방 읽기는 기능 검증용이며, 신호 파일이 갱신되지
않아 답변 인지는 2초 폴백 폴링으로 동작한다.

```mermaid
sequenceDiagram
    participant W as wakeword.py
    participant S as server.py
    participant A as 뮤즈 앱
    participant F as transcript 캐시 파일

    alt chat_room.mode = main (기본)
        W->>S: chat_select_room "__main__"
        S->>A: "기본 채팅으로 돌아가기" 버튼 클릭
        W->>S: chat_ask 전송
        A-->>F: 답 도착 시 파일 갱신
        F-->>S: 변경 감지, read 1회 확인
    else chat_room.mode = side (검증용)
        W->>S: chat_select_room side_room 제목
        S->>A: 사이드 방 버튼 클릭
        W->>S: chat_ask 전송
        Note over S,F: 파일 갱신 없음
        S->>A: 2초 폴백 폴링 read 반복
        A-->>S: 새 답 확인
    end
```
