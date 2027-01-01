# silent-hub tests

Monitor page, SSH status, Nexus SYS resource panel, terminal image preview, safe local pull helper, monitor auth digest (non-ASCII token/cookie), supervised-module stop flag path, UTF-8 BOM tray-config readers, `tray-config.schema.json` contract (`tray-config.json` validation, invalid-value rejection, stdlib-only fallback validator), `/health` 5-field baseline helper (`health_contract.py`), Macros tab (API/TUI/web wiring), M11 Phase 1 read-only file browser (quick search, selection/invert, sort direction, root switcher, preview), M11 Phase 2 safe file writes (copy/move/mkdir/confirmed delete, root boundary and web API auth checks), M11 Phase 3 CLI agent integration (`agent-bridge` only, message/path/reply bounds, alias allowlist, bridge-down fallback, 409/429/502/504 mapping, web API auth/Origin checks, TUI overlay and web modal/overlay wiring, without real CLI calls) tests.

YouTube 위젯 창 실행 경로 공통화(트레이 메뉴·PhoneBox·monitor·remote-mcp가 모두 같은 `youtube-singleton.ps1`과 `open-web-widget.ps1`을 거치는지, 창 탐색 중복이 없는지) 테스트.

유튜브 광고 스킵 감시(`youtube/youtube-ad-skip.ps1`) 회귀 테스트: 창 제목 판정(일반 Chrome 탭 창·`--app=` 위젯 창·비유튜브 제외), 건너뛰기 버튼 이름(한국어·영어·카운트다운) 판정, 창/버튼 판정 로그, `-Diagnose` 읽기 전용, 포커스 비탈취 정적 안전 검사, 트레이 설정·실행 인자 연결.

scrcpy 폰 연결 스크립트(`scrcpy/connect-scrcpy.ps1`) 연결 모드 회귀 테스트: 전체 연결(무선 mDNS + USB, USB 2대 이상 포함), `-Serial` 쉼표 구분·문자열 배열 다중 선택, 단일 선택과 `-Name`, `-ListOnly` JSON 목록, 중복 항목 정리, 이미 실행 중인 scrcpy 창 건너뛰기. pwsh가 있는 POSIX 환경에서는 가짜 `adb`/`scrcpy`로 스크립트를 실제 실행해 검증하고, 그 밖에서는 같은 계약을 원문 정적으로 검사합니다.

scrcpy 폰 연결 스크립트(`scrcpy/connect-scrcpy.sh`) macOS·Linux 회귀 테스트(`test_scrcpy_connect_sh.py`): `connect-scrcpy.ps1`과 같은 전체 연결(무선 mDNS + USB), `--serial` 쉼표·반복 다중 선택, 단일 선택과 `--name`, `--list` JSON 1:1 출력, 중복 정리, 이미 실행 중인 scrcpy 건너뛰기, 페어링 대화형(pty)/비대화형 처리를 가짜 `adb`/`scrcpy`/`ps`로 검증합니다. `bash`가 있는 POSIX 환경에서 실제 실행하고, 스크립트 계약은 정적으로도 검사합니다.

scrcpy TUI·웹 공용 페이지 테스트(`test_scrcpy_tui.py`, `core_scrcpy.py`·`tui_pages.py`·`web/tui_page.py`): JSON 목록 파싱과 오류 안내, 시리얼 토큰 정규식 거부, Windows/POSIX 명령 구성(`shell=False`·시리얼 검증), 목록 캐시·비동기 연결 상태, `page_items("scrcpy")`의 TUI·웹 공통 항목과 `[x]`/`[ ]` 표시, `Space`/`Enter`/`a`/`r` 키 동작(단일·다중·전체 연결), TUI 배선과 웹 `POST /api/page/action` 인증·Origin 검사를 실제 `adb` 없이 검증합니다.

숨은 이스터 에그(`iddqd` → `doom-ascii` 런처) 테스트(`test_tui_doom.py`): `IddqdDetector`의 대소문자 무시·오타 리셋·겹친 입력(`iiddqd`)·타임아웃·특수 키 리셋, 에셋 탐색 우선순위(`SILENT_HUB_DOOM_DIR` → `~/.silent-hub/doom/`, `SILENT_HUB_DOOM_WAD`, 대소문자 무시 WAD·`which` 폴백), `build_doom_command` 인자와 `SILENT_HUB_DOOM_SCALING`·Windows 레거시 기본값, `launch_doom`의 누락 안내 화면·`y` opt-in 다운로드·`subprocess.run` 호출과 터미널 suspend/resume 순서·예외 시 복귀, `download_doom_ascii`의 공식 릴리스 자산 선택·zip 안전 추출을 실제 바이너리·네트워크 없이 검증하고, `tui.py`의 감지기 연결 지점을 정적으로 확인합니다.

크로스플랫폼 어댑터 회귀 테스트(`test_cross_platform_adapters.py`): `platform_ops.py`의 `platform_key`/macOS `os.name=posix` 구분·`resolve_powershell`/`run_powershell` 폴백·`terminate_process`·`open_web_widget`·`restart_tray`, `control-chat-ui/window_probe.py`의 Windows/macOS/Linux 모의 출력 파싱과 도구·권한 부재 시 빈 목록 폴백, `caption_posix.py` 공용 캡션 계약과 POSIX PID 처리, `core_status`/`core_service` 비Windows 폴백, `control-chat-ui/server.py` 비Windows 응답, README의 실기 미검증 표기, `shell=True` 부재를 모의 `subprocess` 출력으로 검증합니다(실제 macOS/Linux GUI 실기는 미검증).

계약 테스트 확장(`test_scrcpy_core_edges.py`, `test_m11_edges.py`, `test_platform_ops_edges.py`, `test_tray_config_schema.py`, `test_health_contract.py`): 기존 스위트가 다루지 않은 가장자리만 검증합니다. `core_scrcpy.py`의 시리얼 128자·64개 한도, 반복 불가능한 입력의 `ScrcpyError` fail-closed, 장치 목록 정규화(대소문자·알 수 없는 kind·240자 절단), `_friendly_error` 잡음 줄/폴백 문구, 목록·연결의 OSError·타임아웃·비정상 종료 경로, 캐시 강제 조회 예외 흡수와 갱신 중복 방지, `connect_status` 복사본. `tui_m11.py`의 선택·찾기·정렬·루트 순환 빈 입력/비정상 커서, `_m11_hex_rgb` 폴백, 에이전트 별칭 64자 경계와 `m11_list_agents` dict 분기, `m11_clip_reply` 200줄·32KB·None 경계, `render_m11_frame` 목록 없음 오류·커서 클램프·선택 표시·미리보기 오프셋 클램프. `platform_ops.py`의 시스템 리소스 헬퍼 경계와 psutil 부분 실패, `ss`→`lsof`→`netstat` 폴백 체인, macOS launchctl 실패/이미 로드/kickstart 경로, Linux 텍스트 폴백 잡음 줄과 crontab 경계. `tray-config.schema.json`의 경계값 허용·중첩 알 수 없는 키/필수 필드 거부·stdlib 대체 검증기 단독 검증·지원 키워드 가드, `health_contract.py` 기본값·타입 경계.

remote-mcp 쪽은 `tools/silent-hub/remote-mcp/tests/test_contract_matrix.py`가 기본 `/mcp` vs `?compact=1` vs `?group=muse|core|chat`의 도구 수·바이트 감소 불변식, `verbose: true` 전체 보존, 실패 경로의 전체 `stderr` 보존, 워커 정보 로그 생략(PR #71), 세션형 도구 compact 경로, `agent_chat_enabled` 게이팅, MCP 프로토콜/HTTP 표면을 고정하고 `remote-mcp/tests/test_health_contract.py`가 `/health` 5필드 기준(PR #50)과 설정 리로드 반영을 검증합니다.

Run in CI by the `Python unit tests` job (`.github/workflows/static-checks.yml`) with `python3 -m unittest discover -s tools/silent-hub/tests`.
