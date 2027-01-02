# silent-hub 작업 지침

README는 비개발자 표현으로 쓰고, 기술적인 내용은 이 문서에 적습니다.

## 모든 기능의 기본 탑재 기준

새 기능·수정은 아래 6개를 모두 만족해야 "탑재"로 본다. 세부 정본은 각 절과 루트 `AGENTS.md`다.

1. **TUI·웹 동시 반영·단일 정본**: 같은 기능을 두 번 구현하지 말고 로직은 기존 정본 모듈(`core_*.py`, `macros.py` 등)이나 새 경로의 전용 모듈 하나에 두고, 화면은 `tui_*.py`·`web/`, 실행 경로는 공용 함수 하나를 쓴다. TUI·웹이 같은 선택 상태(`tui_pages.page_items`·`pageSel`→서버 `sel`)와 실행 대상을 공유하게 하고, 키 바인딩이 매체·플랫폼마다 다르면 힌트 줄도 같은 정본에서 나눈다(`PAGE_HINT`/`WEB_PAGE_HINT`처럼).
2. **보안·인증·경계 기본값**: `GET`은 `read_allowed`, `POST`는 `_origin_ok()` → `authenticated()`를 기본으로 하고, 경로 입력은 `_m11_pick_root`·`_m11_resolve_inside` 같은 허용 루트 경계(`..`·심볼릭 링크 이탈 차단)를 재사용한다. 외부 CLI는 `shell=False` 허용 목록 경로 하나만 쓰고 토큰·프롬프트·응답 본문은 로그에 남기지 않는다.
3. **비차단·경합·오류 가시성**: 느린 I/O·외부 호출은 비차단으로 처리하고 `rootGen`·`seq` 같은 세대·소유권 가드로 늦은 응답이 현재 상태를 덮지 않게 한다. 예외는 `except ...: pass`로 삼키지 않고(`silent-log` 준수) 안내 줄·로그로 원인을 드러낸다.
4. **터미널·웹 UI 품질**: 80×24·60칼럼에서도 안내 줄과 선택 행이 밀리지 않게 한다. 선택 행 내부 `\x1b[0m`이 배경색을 끊지 않게 하고, 빈 목록 헤더는 강조하지 않으며, 웹 입력의 IME 조합(`isComposing`)·Ctrl/Cmd/Alt 단축키를 가로채지 않는다.
5. **테스트·문서·검증**: 회귀 테스트를 `tests/`에 실제 CLI·외부 호출 없이(주입·더미 서버) 추가하고, 연관 `README.md`(`README.md`·`web/README.md`·`tests/README.md`)를 같은 커밋에서 고친다. JS 런타임이 없는 환경에서는 브라우저 실실행·Windows 실기 입력처럼 못 한 검증을 보고에 명시한다. 로컬 훅은 변경 파일 초경량, 전체 검증은 CI에서 한다.
6. **웹 전용 기능 지양·플랫폼 한정 기능 원천 차단**: 모든 신규 기능은 공용 코어와 `tui_pages.page_items()` 모델로 구현해 TUI에 반영하면 웹에도 자동 반영되게 하며, 웹 전용 자체 기능은 두지 않는다. 특정 플랫폼(Windows·macOS·Linux)에서만 동작하는 기능은 도입 단계에서 원천 차단하고, OS 고유 API가 불가피한 예외만 사유와 크로스플랫폼 대안을 함께 명시한다.

## UI 원칙: TUI가 기본, GUI는 플랜 B

- 이 도구의 기본 UI는 TUI(터미널)이다. 새 화면·기능은 반드시 터미널에서 먼저 동작하게 만들고, 웹·GUI는 그 다음이다.
- GUI(GUI Monitor, GUI 탭 등)는 플랜 B다. TUI로 되는 일을 GUI로 대체하지 않고, GUI에만 있는 기능을 만들지 않는다. GUI 쪽은 나중에 모아 별도로 분리할 수 있게 경계를 유지한다.
- 웹 페이지의 TUI 화면(Nexus·Services·Storage·VUI)은 콘솔 TUI와 같은 배치·키·수치를 따르고, 둥근 모서리 같은 GUI 장식을 넣지 않는다. 프레임은 박스 드로잉으로 완전히 닫는다.
- 테마 컬러는 `core.THEMES`(`crt-green`·`ega`·`codec`)가 단일 정본이고, 기본값은 `tray-config.json`의 `tui.theme`(기본 `crt-green`), 실행 중 바꾼 값은 git이 추적하지 않는 `tmp/tui-state.json`의 `theme`이다. `core.get_tui_theme`/`set_tui_theme`/`get_theme_palette`로 읽고 쓰며, 화면 코드에 색을 직접 박지 않는다. TUI `/theme <이름>`, CLI `theme`/`theme-set`, 웹 `/api/theme`·상단 테마 셀렉트, `/api/frame?theme=`가 모두 같은 정본을 쓴다. `ega` 팔레트는 IBM EGA 16색(`core.EGA_16`) 밖의 색을 쓰지 않고, `codec`의 무전 태그(`140.85 · PTT`)는 `headerTag` 메타데이터가 있는 테마에만 붙는다.
- TUI 화면 렌더링은 `tui.py`와 그 화면 모듈(`tui_style.py`·`tui_screensaver.py`·`tui_voice.py`·`tui_nexus.py`·`tui_monitor.py`·`tui_repo.py`·`tui_m11.py`·`tui_macros.py`·`tui_shell.py`)에서만 한다. `tui.py`는 진입점으로 남아 공개 이름을 재수출하므로 외부·웹은 계속 `tui.<이름>`을 쓴다. 웹은 서버 프레임을 표시만 하고, 같은 화면을 자바스크립트로 다시 그리지 않는다.
- 탭·화면 이름도 이 구분을 드러낸다. 단위 기능별로 `Services`(서비스 제어)·`Storage`(저장소 용량)·`SSH`·`Tasks`·`Agents`·`Reason`·`Phones`·`M11`·`Macros`·`Settings` 탭이 하나씩 맡는다. 구 `Monitor` 탭(`data-view="main"`)은 중복이라 없앴고 그 기능(상단 요약 `OK`/`WARN`/`DOWN`·필터·업데이트 배지·로그 꼬리 5줄·SSH 한 줄 요약)은 `Services` 탭이 흡수했다. `Storage`는 `Monitor` 안 `d` 키 상세에서 독립 `Storage` 탭으로 되살렸다. 웹·TUI 탭과 순서는 `core.VIEW_ORDER`(`nexus`·`services`·`storage`·`ssh`·`tasks`·`agents`·`reason`·`scrcpy`·`m11`·`macros`·`settings`)가 단일 정본이고, `APP_SHELL_TABS`·웹 탭 버튼·`SS["views"]`·상태바 탭 수가 모두 거기서 파생한다. 탭 라벨은 `tui_shell._TAB_LABELS` → `APP_SHELL_TABS`가 정본이며 `web/tui_page.py`에 라벨을 따로 적지 않는다(새 탭은 `VIEW_ORDER`와 `_TAB_LABELS`에만 추가). 독립 채팅 탭은 없앴고 채팅은 `Nexus` 패널에만 있다.
- **전환 호환**: 옛 화면 이름·URL·API(`main`·`monitor`→`services`, `repo`·`repo_size`→`storage`)은 `core.VIEW_ALIASES` 한 곳에서 별칭 처리한다(`tui_shell.APP_SHELL_VIEW_ALIASES`·`SS.viewAliases`가 파생, `core.step_view`·`core.normalize_view`·웹 `tui_page.render`/`page_sel_meta`·TUI `apply_view`·`/api/frame`이 같은 별칭을 쓴다). Nexus 슬래시 명령 이름(`/monitor`→`services`·`repo_size`→`storage`)과 `tui_monitor.render_frame`(`--once`·호환용)은 그대로 둔다.
- 스크린세이버는 코드레인 전용이다. `tui_screensaver.render_screensaver_frame`은 오브 없이 코드레인만 그리며 `show_orb`·`voice_level` 인자를 받지 않는다. 뉴럴 오브는 Nexus 상단 VUI(`render_vui_frame` → `tui_nexus.render_nexus_frame`)에만 남기고, 스크린세이버의 오브 표시·오브 on/off 토글(`ss_show_orb`, `a`/클릭 키, 힌트 문구, 웹 `오브` 버튼·`orb` 쿼리)은 두지 않는다. 스크린세이버 힌트(`SS_HINT_SUFFIX`)는 `[r]레인 [Esc]복귀`다. `Space`/`Enter` 상태 전환 키는 두지 않는다(코드레인 전용이라 음성 상태를 바꿔도 화면이 달라지지 않음). Nexus VUI(`render_vui_frame(hint="")`)는 같은 힌트를 그리지 않는다(스크린세이버 전용 키가 Nexus에서는 무동작).

## 공용 코어 모듈 구조

- `core.py`는 진입점·재수출 파사드다. 구현은 책임별 `core_config.py`(경로·메타·설정 IO)·`core_update.py`(버전·업데이트)·`core_status.py`(프로세스·작업·포트·SSH·스냅샷, `_lock`/`_cache`)·`core_service.py`(시작/중지)·`core_scrcpy.py`(scrcpy 폰 목록 조회·연결·무선 페어링·Tailscale IP 조회, `shell=False`·시리얼 검증·캐시)·`core_reason.py`(Reason Network 팀 상태, 로컬 CLI/MCP만·회전형 `refresh_token` 미호출·캐시)·`core_voice.py`(음성 상태·진단·캡션·레벨)·`core_voice_backend.py`(음성 백엔드 전환)·`core_net.py`(페어링 주소·agent-bridge 채팅)·`core_chat.py`(Nexus 채팅 로그 JSONL 영속화·마스킹·조회)·`core_tui_settings.py`(테마·전환키·앱 쉘·채팅 높이·Settings)·`core_refresh.py`(탭별 실시간 갱신 주기 정책)·`core_errors.py`(오류 표시 정본)에 나뉘고, `core.py`가 모든 공개/비공개 이름을 그대로 재수출한다. 외부·웹·테스트는 계속 `core.<이름>`을 쓴다.
- **오류 표시 정본은 `core_errors.py` 하나다**: `core.record_error(source, exc)`가 비밀값을 가린 한 줄 요약(`error_summary`, `mask_chat_secrets`)을 만들고 `[core] <source> failed: <요약>` stderr 로그와 상태 오류 레코드를 같은 값으로 남긴다. 성공으로 해소되면 `core.clear_error(source)`, TUI 상태 화면은 `build_status()["errors"]`(상태 필드 + `core_errors.status_errors()`)를 앱 쉘 상태표시줄(`! 오류 N`)과 Services 탭 오류 행으로 보여 준다. 트레이·브리지 런처는 `hub-errors.ps1`의 `Write-HubError`/`Clear-HubError`로 같은 공유 저장소 `tmp/hub-errors.json`에 쓴다. 포커스를 뺏는 팝업(`MessageBox`·풍선 알림·`Show-SilentError` 오류 창 폼)을 새로 만들지 않는다.
- Nexus 채팅 로그의 정본은 `core_chat.py`와 `tmp/nexus-chat.jsonl`이다. TUI(`tui.py`)와 웹 서버(`monitor-server.py`·`web/tui_page.py`), `GET /api/chat`이 모두 같은 저장소를 쓰고, 넣기 전·읽을 때 비밀값/토큰을 `mask_chat_secrets`로 가린다. 화면별 메모리 목록을 따로 영속화하지 말고 `core.chat_log_append`·`chat_log_load`·`chat_log_lines`를 거친다.
- 하위 `core_*.py`는 다른 하위 모듈의 함수나 기본 경로(`HERE`)를 호출할 때 `core` 파사드를 호출 시점에(`_core()`) 거친다. 그래서 테스트가 `core.list_processes`·`core.stop_service`·`core.HERE`·`core.read_voice_level` 등을 몽키패치해도 예전처럼 동작한다.

- 예약 작업 목록(TUI·웹 `tasks` 화면)은 `core_status.refresh_overview()`가 만든다. Windows에서는 작업 스케줄러 루트 폴더에서 읽되 `is_repo_task()`로 저장소 소속 작업만 표시한다: (1) `tray-config.json`의 `taskName`·`services[].task`·`periodicTasks[].task`·`exemptTasks[].task`(대소문자·공백 무시 이름 일치), (2) 저장소 스크립트가 등록하는 이름(`_REPO_TASK_NAMES`) 또는 `silent_sdk-`·`silent-sdk-` 접두사, (3) 작업 `Actions`(`Execute`·`Arguments`·`WorkingDirectory`)에 저장소 루트 경로나 `silent_sdk`가 포함. OneDrive처럼 무관한 루트 작업은 목록에서 뺀다(블랙리스트가 아닌 허용 목록). 표시 필드는 `name`·`state`·`last`에 `next`(`NextRunTime`, `MM-dd HH:mm`)·`lastResult`(`LastTaskResult` 정수, TUI는 `0x..` 표기, `0x0` 성공·스케줄러 `S_` 대기 코드는 중립, 그 밖은 `! 결과` 경고)·`principal`(`Principal.UserId`)을 더한다. POSIX 어댑터는 어댑터가 주는 값(`next`·`lastExit`)만 싣고 나머지는 생략한다.
- 에이전트 프로세스 목록(TUI·웹 `agents` 화면)은 `core_status.refresh_overview()`의 `processes`를 공유한다. Windows는 `Win32_Process`에서 `SessionId`(0→`S0`·1 이상→`S1+`)·`GetOwner` 실행 계정(`SYSTEM` vs 사용자명)·`CreationDate` 가동 시간·`UserModeTime`+`KernelModeTime` 누적 CPU·`Get-NetTCPConnection` PID별 리스닝 포트·`ParentProcessId` 존재 여부(부모가 없으면 `! 고아`)를 싣는다. 허브 자신의 상태 조회 `-Command`(`Get-CimInstance`·`Win32_Process`·`Get-ScheduledTask`·`Get-NetTCPConnection`·`ConvertTo-Json`)와 저장소 경로(`silent_sdk`)만 걸린 단순 래퍼 셸(powershell·pwsh·cmd·bash·sh 등)은 `is_noise_process()`로 제외하고, 실제 에이전트 실행(`claude`·`codex`·`kilo`·`agy`·`hermes`·`opencode`·`cline`·`junie`·`freebuff`·`devin`·`WindowsSandboxRemoteSession` 등)은 유지한다. POSIX에서는 Win32 전용 정보를 생략하고 이름·PID·명령 요약만 보여 준다.

## 화면 전환키

- TUI·웹 공통 화면 전환키는 `tray-config.json`의 `tui.keybindings`(`prevView`/`nextView`, 기본 `left`/`right`)를 기본값으로 읽고 `tmp/tui-state.json`의 `keybindings`가 우선한다. `core.load_tui_keybindings()`가 기본값과 병합해 읽고(TUI `run_tui`와 웹 `web/tui_page.py` → `SS.keybindings`), 잘못된 설정은 기본값으로 폴백한다.
- TUI 공통 제어키의 정본은 `tui_keys.py`(`CONTROL_KEYS`·`view_switch_step`·`tab_view_step`·`tab_digit_index`·`list_step`·`is_control_key`·`is_back_or_quit`·`common_view_target`)이고, 모든 탭이 이 표 하나를 읽는다. 탭 전환은 `core.VIEW_ORDER` 순서로 `←`/`→`(설정 키)·`Tab`/`Shift+Tab`·숫자 `1`~`9`(앞의 9탭)이고, 목록 이동은 `W`/`S`·`↑`/`↓`·`j`/`k`(두벌식 자모 포함), 실행 `Enter`, 새로고침 `r`, 뒤로/종료 `Esc`/`q`(Services에서는 종료, 다른 탭은 Services로 복귀)다. `r`는 자동 폴링이 없는 `Storage`·`M11`·`Macros`·`Settings`에서도 그 탭의 내용을 다시 읽는다(Settings는 `tmp/tui-state.json` 우선·기본값 `tray-config.json`의 테마·코드레인·음성·전환키 재읽기). 텍스트 입력·모달 상태(Settings 키 캡처, `Phones` 페어링 입력, M11 작업·에이전트·미리보기·도움말·찾기, Services 필터, Nexus 채팅 포커스)에서는 `common_view_target(blocked=True)`로 공통 탭 전환키를 가로채지 않는다. Nexus 채팅 입력란 포커스 중(`nexus_focused and not nexus_minimized`)에는 방향키·숫자·`Tab`(포커스/접힘 토글)·문자를 입력에 쓰고, 포커스가 없으면 채팅창이 1줄 바로 자동 접힌다(1줄 바 클릭·`Enter`·`/`로 펼침+포커스, 블러 상태에서는 다른 탭과 같이 `Tab`/`Shift+Tab`·숫자키·화살표로 탭 전환, `q`로 Services 복귀). `Storage` 탭의 폴더 진입·상위 이동은 `Enter`/`l`, `Backspace`/`h`로 유지한다. `Services` 탭은 구 `Monitor`의 키(`/` 필터·`l` 로그 꼬리·`u` 업데이트·`d` Storage 이동·`Space`/`m` 스크린세이버·`Esc`/`q` 종료)를 흡수한다.
- 웹은 상단 탭(`data-view`)을 같은 설정 키로 순환 전환하며 `<input>`/`<textarea>` 포커스 중에는 가로채지 않는다. TUI `M11` 탭에서는 `←`/`→`가 탭 전환보다 그리드 열 이동을 우선 처리하고(탭 전환은 `Shift+←`/`→`, `Tab`/`Shift+Tab`, 숫자키), `↑`/`↓`·`Home`/`End`/`PgUp`/`PgDn`·`Enter`·`Backspace` 등 M11 파일 탐색 키를 먼저 처리한다. M11은 예외로 `q`가 빠른 찾기 문자이고 영문자 입력이 빠른 찾기라 `W`/`S`를 이동에 쓰지 않는다(행 이동은 `↑`/`↓`·`j`/`k`, 폴더·상위 이동은 `Enter`/`l`·`Backspace`/`h`). M11 작업 모달·에이전트 프롬프트·결과 오버레이·미리보기·도움말·찾기 입력 중에는 `Tab`·화살표·숫자키가 탭을 바꾸지 않는다(에이전트 프롬프트의 `Tab`은 별칭 순환). 웹 `M11` 탭에서는 `Tab`(패널 전환)·`↑`/`↓`·`Enter`·`Backspace` 등 M11 파일 탐색 키를 먼저 처리한다.

## Reason 탭 (Reason Network 연결 상태)

- `Reason` 탭(`view` 이름 `reason`)은 `tui_pages.page_items("reason", status)` 하나를 TUI와 웹이 공유한다. 표시 열은 장비/에이전트·상태·`unreachable`·`push`/`pull`(tier)이며 확인된 필드만 그대로 보여 주고 없는 값은 `-`다(`유휴`/`작업중` 같은 전용 필드는 가정하지 않는다).
- 조회 정본은 `core_reason.py`다. 로컬 `reason-network`/`reason` 바이너리만 감지해 로컬 MCP stdio `list_team` 또는 `reason network who`를 `shell=False`·5초 타임아웃으로 실행하고 짧게 캐시한다. **원격 OAuth 엔드포인트와 1회용 회전형 `refresh_token`은 절대 호출하지 않는다**(폴링이 토큰을 소진하지 않게). 바이너리가 없으면 크래시 없이 `"미설치"` 상태를 돌려준다.
- tui.py·web/tui_page.py는 `core.reason_cached_status()` 캐시를 페이지 상태에 합치고, TUI `R`는 `core.reason_refresh_async()`로 다시 조회한다.

## M11 탭 (단일 창 다중 열 그리드·안전 쓰기·CLI 에이전트)

- `M11` 탭은 `tools/m11-opentui/src/{theme,config,fs}.ts`를 확장자색·표시 형식의 정본으로 삼는다(확장자색: `exe/com` `#55FF55`, `bat/cmd` `#FFFF55`, `doc/txt/md/hlp` `#00AAAA`, 기본 `#AAAAAA`, 디렉터리 `#AA5500`). `web/tui_page.py`의 `M11_EXT_COLORS` 등과 `SS.m11` 주입값을 `theme.ts`와 어긋나게 두지 않는다.
- M11의 크롬·패널 바탕·테두리·머리글·상태줄·단축키줄 색은 현재 활성 테마(`core.THEMES`의 `bg`·`top_bg`·`border`·`border_bright`·`accent`·`sel_bg`·`sel_fg`·`label_bg`·`label_fg`·`text_dim`·`text_bright`·`down`)를 따른다. TUI `tui_m11.render_m11_frame(theme=...)`와 웹 `SS.themePalette`→CSS 변수 `--m11-*`(`applyThemePalette`)가 같은 역할 이름을 쓴다. **파일명 확장자색(목록 항목의 `color`/`SS.m11.extColors`)만은 테마와 무관하게 오리지널 Mdir III 색을 그대로 유지한다.**
- TUI `M11` 탭 본문은 좌/우 듀얼 패널이 아니라 **단일 창 다중 열 그리드**(`tui_m11.render_m11_frame`, `active_panel` 없음)다. 열 수는 `m11_grid_columns()`(화면 폭 허용 최대 ∩ 항목 수 기준, 1에서 6열, 5~6열은 `m11_cell_layout()`이 크기 열 생략)로 정하고, 한 열은 `m11_grid_rows()`가 15행을 상한으로 항목을 균등 배치한다(창을 최대화해 세로가 길어져도 1열로 줄지 않고 가로 폭에 따라 2~6열로 늘어난다). 열 우선 배치·우측 스크롤바·하단 펑션키 바(`M11_FOOTER_ITEMS`: F1 도움말·F10 MCD·F11 QCD·F12 메뉴·Alt+X 나가기)를 쓴다. 목록 끝에는 `m11_display_items()`가 붙이는 `[-A-] [-B-] …` 드라이브 버튼 행이 있고, 선택·파일 작업·빠른 찾기(`m11_op_targets`·`m11_select_all`·`m11_invert_selection`·`m11_quick_indices`)는 `is_drive` 항목을 제외한다. `[`/`]`는 `m11_drive_step()`으로 드라이브 버튼 사이를 옮기고 `Enter`가 그 루트로 전환한다. 파일명 확장자색(`entry['color']`)은 단일 창에서도 그대로 유지한다.
- TUI 키 입력 디코더는 `Alt+문자`(`alt+<c>`), `F1`/`F4`/`F9`~`F12`, `Shift+←`/`→`, `Tab`/`Shift+Tab`(`shift+tab`), Windows `Ctrl+I`·`Ctrl+Z`를 토큰으로 돌려준다. M11 파일 찾기(`find`)는 Windows `Ctrl+I`와 `Alt+I`만 쓰고 `Tab`은 상위 탭 전환이다(POSIX `Ctrl+I`는 `Tab`(0x09)과 같은 바이트라 찾기는 `Alt+I`를 쓴다). POSIX `Ctrl+Z`는 M11 탭에 있는 동안만 `ISIG`를 꺼 키로 받는다(`tui.py` `_sync_m11_isig`, 탭 이탈·종료 시 복원). 토큰→동작 표는 `tui_m11.normalize_m11_key()` 하나다.
- 서버 API `GET /api/m11/list`·`/api/m11/preview`는 `read_allowed(query)` 인증과 허용 루트(`REPO_ROOT` 기본) 경계 검증을 함께 한다. `..` 세그먼트는 400, 심볼릭 링크 등으로 루트를 벗어나면 403, 없으면 404, 디렉터리가 아니면 400이다.
- 2단계 파일 쓰기(`tui_m11.py`의 `m11_copy`·`m11_move`·`m11_rename`·`m11_mkdir`·`m11_delete`, 웹 `POST /api/m11/copy`·`/api/m11/move`·`/api/m11/rename`·`/api/m11/mkdir`·`/api/m11/delete`)는 1단계와 같은 허용 루트 경계(`..` 400·이탈 403·없음 404)를 재사용하고, 루트 디렉터리 자체는 복사·이동·삭제할 수 없다. 덮어쓰기는 하지 않는다(`O_EXCL` 파일 복사, 서버 쓰기 락). 대상이 있으면 409, 같은 이름으로의 복사·이동 중복 대상은 409, 자기 자신 안으로 디렉터리 복사·이동은 400, 비어 있지 않은 폴더는 `recursive` 없이 삭제하면 409다. `m11_rename`은 이름 변경 전용으로 정확한 대상 경로만 받아 기존 폴더 이름과 겹치면 409다. 삭제는 `confirm: true`(TUI는 `y` 확인 모달) 없이는 절대 실행하지 않는다. 웹 쓰기 라우트는 모두 `Origin`↔`Host` 검사 + `authenticated(query)`(쓰기 인증)를 요구하고 `read_allowed`(루프백 허용)만으로는 통과시키지 않는다. TUI `F2`·`F5`~`F8`은 Windows(`WIN_VK_TO_KEY`)·POSIX(`POSIX_ESC_KEYS`) 입력 디코더에 모두 매핑되어 있다.
- 3단계 CLI 에이전트 연동은 **이미 있는 `agent-bridge`만 유일한 실행 경로**로 재사용한다(`core_net.py`의 `load_agent_bridge_target()`·`list_agent_models()`·`send_agent_chat()`, OpenAI 호환 `/v1/chat/completions`, `shell=False` argv). hub는 명령 문자열을 받지 않고 임의 셸 실행기·명령 템플릿 입력 UI를 만들지 않는다. `POST /api/m11/agent` 본문은 `{root?, agent, prompt, paths}`뿐이며, `GET /api/m11/agents`는 `read_allowed(query)`(루프백 허용, 브리지 불가 시 200 `bridge:false`; 차가운 `/v1/models` 탐색이 3초를 넘기면 `/health`의 활성 별칭으로 대체), `POST /api/m11/agent`는 `_origin_ok()` 403 → `authenticated(query)` 401 순서로 검사한다(`read_allowed`만으로 통과 불가). `agent`는 `m11_list_agents()`의 활성 별칭 집합(형식 `^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$`)에 있어야 하고 아니면 400·브리지 불가 503이다. `paths`는 최대 20개(초과 413)로 1·2단계 경계 검증(`..` 400, 루트 이탈·심볼릭 링크 탈출 403, 없음 404, 루트 자체·NUL·제어문자·백틱 400)을 거쳐 루트 상대 POSIX 경로만 코드 펜스 안에 줄당 하나로 넣는다. `prompt` 2000자·최종 메시지 8KB(초과 413), 타임아웃 120초(504), 답변 32KB·200줄 클램프(`truncated:true`), 프로세스 전역 실행 락 1건(409), 브리지 429 전달, 브리지 실패 502·브리지 없음 503. 응답에는 클램프한 답변(`reply`)만 싣고, 로그에는 프롬프트·답변 본문과 브리지 토큰을 남기지 않는다(`m11 agent via web` 로그는 별칭·경로 수·소요 시간만). 선택한 루트가 해당 별칭과 실행 가능한 직접 `fallback_models` route들의 `working_directory`와 다르면 첨부 상대 경로의 의미가 어긋나므로 400으로 거부한다. 에이전트는 agent-bridge/CLI 설정 권한으로 저장소를 읽거나(설정에 따라) 고칠 수 있다. hub는 사용자가 입력한 프롬프트와 검증된 경로 목록을 그대로 전달할 뿐 명령을 대신 실행하지 않으며, 에이전트가 실제로 할 수 있는 일은 agent-bridge/CLI 쪽 권한 설정이 결정한다. TUI는 `e`(프롬프트 모달, `Tab` 별칭 순환·`Enter` 실행·`Esc` 취소, 비차단 스레드)와 `g`(마지막 결과 재열기), 웹은 `e`/`E`/`F9`(`#m11AgentOp`)와 `g`/`G`(`#m11Agent` 오버레이)이다. 루트 전환 시 결과 오버레이를 닫는다.
- 파일 실행·MCD·QCD·에이전트 슬롯은 여전히 웹에 없고 터미널 `m11` 소관이다. 웹은 `READ-ONLY` 배지 대신 `SAFE WRITE`·`AGENT` 배지와 작업 모달(`#m11Op`)·에이전트 모달(`#m11AgentOp`)을 쓴다(가짜 버튼 금지).

## Macros 탭 (키보드 매크로)

- `Macros` 탭(`tui_macros.py`·`web/page_macros.js`)은 `macros.py`의 `load_macros`·`validate_macro`·`run_macro`·`list_summary`·`load_summary`·`public_trace`를 그대로 쓰고 매크로 파싱·실행 로직을 다시 구현하지 않는다.
- TUI `Macros` 탭 키: `W`/`S`·`↑`/`↓`·`j`/`k` 선택, `Enter` dry-run 미리보기, `r` 다시 읽기, `a`→`y` 실제 입력, `Esc`/`q` Services 복귀.
- 기본 동작은 dry-run 미리보기다(`run_macro(..., apply=False)`, 비밀값 미해석·부작용 없음). 실제 키 입력은 명시적 확인 뒤에만 한다 — 웹은 `tray-config.json` `macros.webApply: true` + 2단계 confirm + `X-Silent-Tray-Action: macros-apply` 헤더, TUI는 `a` → `y` 확인.
- `GET /api/macros`는 설정 검증 상태와 요약만 돌려주고 텍스트 값·비밀값·`secret_ref`를 싣지 않는다. `POST /api/macros/<name>/run`은 `Origin`↔`Host` 검사 → 인증(`apply`는 `authenticated`, dry-run은 `read_allowed`) → apply 3중 가드 → 설정 로드 순으로 처리한다. trace의 secret 스텝은 `public_trace`로 `length`를 빼고 `value:"***"`만 남긴다.

## Settings 탭

- `Settings` 탭은 테마(`theme`)·음성 백엔드(`voice.backend`)·화면 전환키(`keybindings`)·저사양 코드레인 기본값(`rain`)·인증(로그인/토큰)을 한곳에서 편집한다. 기본값은 `tray-config.json`이지만 실행 중 바꾼 값은 git이 추적하지 않는 `tmp/tui-state.json`(theme·rain·keybindings·chatHeight)과 `tmp/voice-backend.json`(backend)에 저장한다 — 실행 중 추적 파일을 고치면 작업 트리가 더러워져 트레이·웹훅 자동 pull이 스킵된다.
- TUI `Settings` 탭 키: `W`/`S`·`↑`/`↓`·`j`/`k` 행 선택, `Enter`/`Space` 값 변경(전환키 행은 새 키 캡처 — 캡처 중에는 화살표·`Tab`도 탭 전환으로 새지 않고 새 바인딩으로 저장), `r` 설정 재읽기(`tmp/tui-state.json` 우선), `Esc`/`q` Services 복귀.
- `GET /api/settings`는 `read_allowed(query)`, `POST /api/settings`는 `authenticated(query)`를 검증한다. 저장은 `core.save_tui_settings()`가 검증 후 `tmp/tui-state.json`에 원자적 UTF-8(`.tmp` → `os.replace`) 저장하며, 잘못된 값은 400이고 파일을 바꾸지 않는다. 테마·전환키·`rain`의 읽기/쓰기 정본은 `core_tui_settings.py` 한 곳이다.

## Phones 탭 (안드로이드 폰 연결·scrcpy)

- `Phones` 탭(`view` 이름 `scrcpy`)은 `tui_pages.page_items("scrcpy", status)` 항목 모델 하나를 TUI와 웹이 공유한다. 폰 목록은 `core_scrcpy.py`가 `scrcpy/connect-scrcpy.ps1 -ListOnly`(Windows) 또는 `scrcpy/connect-scrcpy.sh --list`(macOS·Linux)를 `shell=False` argv(`build_command`)로 실행해 JSON을 파싱하고, 5초 캐시(`scrcpy_cached_list`)를 프레임이 읽는다. 시리얼 토큰은 `SERIAL_RE`로 검증하고 연결은 `scrcpy_start_connect`로 배경 실행한다.
- 연결된 폰에는 `adb -s <adbTarget> shell getprop ro.build.version.sdk`(Android API)와 `dumpsys battery`(배터리 %), `ip -4 addr show`(Tailscale 100.64.0.0/10 IPv4, secret-ok: CGNAT 범위)를 `shell=False`·2.5초 타임아웃(`DETAIL_TIMEOUT_SECONDS`)으로 읽어 `api`·`battery`·`tailscaleIp`로 싣는다(실패·adb 없음·미연결은 `None`→`-`). `ip` 출력이 막혔거나 CGNAT 주소가 없으면 `tailscale status --json` peer 목록(`HostName`·`DNSName`)을 기기명 후보(`device_name` 인자·`settings get global device_name`·`getprop ro.product.model`)과 정규화 비교해 `tailscaleIp`를 찾는다(`parse_tailscale_peers`·`match_tailscale_peer_ip`, 미매칭은 `None`→`-`). 상세 읽기는 30초 캐시(`DETAIL_CACHE_SECONDS`)라 5초 목록 갱신마다 adb를 호출하지 않고, 목록 갱신 배경 스레드에서만 수행해 UI를 막지 않는다. 연결 방식은 기존 `kind`(`USB`/`무선`) 표기를 유지한다.
- 무선 디버깅 페어링: `Phones` 탭에서 `p`를 누르면 `host:port 코드` 입력 모드가 되고 `Enter`로 `core.scrcpy_start_pair`(`adb pair <host>:<port> <code>`, `shell=False`)를 배경 실행한다. 코드는 6자리 숫자만 허용(`validate_pair_code`)하고, 상태·메시지·로그·파일 어디에도 남기지 않으며 adb 출력에 섞여 나오면 `***`로 가린다. 오류는 상태줄에 그대로 보여 준다. 웹은 같은 `p` 키로 입력받아 `POST /api/page/action` `{view:"scrcpy", key:"pair", target, code}` → `core.scrcpy_start_pair`로 넘긴다. 성공한 페어링의 대상 `host:port`만 `save_last_pair_target`이 작은 런타임 상태 파일 `tmp/scrcpy-pair.json`(`{"lastPairTarget": ...}`, `load_last_pair_target`으로 검증 조회)에 원자적으로 기록한다. 6자리 코드는 이 파일에도 남기지 않는다. Phones 페어링 입력칸을 열 때(TUI `p`는 `tui.py` `pair_input_default()`, 웹은 프레임 메타 `pairTarget`을 `prompt` 기본값으로 사용) 이 마지막 성공 대상만 미리 채우고, 6자리 코드는 미리 채우지 않는다.
- 키는 `W`/`S`·`↑`/`↓`·`j`/`k`(선택 이동), `Space`(다중 선택 표시 `[x]`/`[ ]`), `Enter`(선택 폰 연결, 없으면 커서 폰), `a`(전체 연결), `p`(무선 페어링), `r`(목록 새로고침), `Esc`/`q`(Services 복귀)이고 해석은 `tui_pages.handle_page_key` 한 곳이 맡는다. 페어링 입력 중에는 `Tab`·숫자·화살표가 탭 전환으로 새지 않는다. 웹은 같은 키를 `POST /api/page/action`(`_origin_ok()` 403 → `authenticated(query)` 401 → `tui_page.page_action_payload`)으로 넘기고, 다중 선택 표시는 `chk=` 쿼리로 프레임에 전달한다. 웹 JS에 연결 로직을 따로 두지 않는다.

## Windows Sandbox 실행

- `Services` 탭 맨 아래 `Windows Sandbox`를 `Enter`로 실행할 때 `core_service.start_sandbox`는 먼저 로그인 자동 실행과 같은 예약 작업 `Sandbox`를 시작하고, 작업 시작이 실패(권한 거부·작업 누락 등)하면 같은 런처 `tmp\sandbox\open-sandbox.ps1`을 `conhost.exe --headless`로 직접 실행해 연다. `tools/shared/lib-autostart.ps1`의 `Grant-AutostartTaskAccess`를 `setup-silent-hub.ps1`(`Grant-WatchedTaskAccess`)과 `setup-sandbox.ps1`이 함께 써서 샌드박스 작업에도 사용자 FA 권한을 준다(관리자 셋업이 만든 작업은 사용자에게 FR만 있어 일반 권한에서 `Start-ScheduledTask`가 실패함). `setup-sandbox.ps1`을 단독 재실행할 때도(준비 완료로 건너뛰는 경로 포함) FA 권한을 맞춘다.

## 레이아웃 바로잡기 (PowerToys Workspaces)

- 진입점은 트레이 메뉴 `🧩 레이아웃 바로잡기`와 전역 단축키 `Ctrl+Alt+W`뿐입니다(`Invoke-LayoutFix`). 웹·TUI에는 노출하지 않습니다.
- 보정 로직 정본은 `platform-windows/layout-fix-lib.ps1` 하나입니다(`Get-LayoutFixCliPath`·`Get-LayoutFixWorkspace`·`Initialize-LayoutFixApi`·`Sync-LayoutFixWindow`·`Get-LayoutFixOutcome`). `tray-status.ps1`과 수동용 `layout-fix.ps1`이 함께 dot-source하며, dot-source에는 실행 부작용이 없어야 합니다. `Add-Type`은 `'LayoutFixWin' -as [type]` 가드로 프로세스당 1회만 컴파일하고 트레이 시작 때 미리 컴파일합니다.
- 트레이는 자식 PowerShell/conhost를 띄우지 않고 `ProcessStartInfo`(`UseShellExecute=$false`, `CreateNoWindow=$true`, stdout/stderr 리다이렉트 없음 — 파이프 교착 방지)로 `PowerToys.WorkspacesCLI.exe launch --name <세트> --timeout 60`을 직접 실행해 100ms WinForms 타이머로 `HasExited`를 폴링합니다(`Process.Exited` 스레드풀 이벤트에서 WinForms를 직접 만지지 않음). 70초 감시 타이머 초과 시 자식을 종료하고 `finally`에서 실행 상태·아이콘·툴팁·메뉴를 복원합니다. 중복 입력은 조용히 버리지 않고 `layout-fix-skip`(`reason=already-running`)으로 기록합니다.
- 실행 중 피드백은 아이콘(DeepSkyBlue 점+흰 배지), 툴팁(63자 제한), 메뉴 항목(비활성화 + TUI `SPINNER_FRAMES`와 같은 Braille 스피너 100ms 회전)입니다. `Sync-TrayIcon`은 실행 중 아이콘·툴팁을 덮어쓰지 않고, 메뉴 시그니처(`layout=`)에 실행 상태를 포함해 메뉴 재생성 때도 비활성화·스피너가 유지되게 합니다. 풍선(`Show-TrayNotice`)은 3초 이상 지연될 때와 실패(종료 코드별 문구)일 때만 띄우며 시작·성공 풍선은 없습니다.
- 계측은 `tmp/logs/tray-events.log`의 `layout-fix-start`/`layout-fix-done`(`cli_ms`·`correct_ms`·`total_ms`·`exit_code`·`corrected`·`skipped`·`missing`·`recorrected`)에 남깁니다. `workspaces.json`과 `Get-Process`는 CLI 종료 후 새로 읽습니다(캐싱 금지). 보정 규칙(maximized 스킵·`IsZoomed` 스킵·저장 rect와 다를 때만 `SetWindowPos 0x0014`)은 유지하고, 보정 후 rect를 다시 읽어 비동기 DPI 재조정이 있으면 최대 2회만 재보정합니다. 종료 코드는 0/2/3/4/6/9/10/12만 근거 있는 문구를 쓰고 그 밖의 코드는 일반 실패 문구와 로그(`exit_code`)로 처리합니다(`$LASTEXITCODE`/종료 코드 무시 금지).

## 싱글톤 구조

- 아이콘: 색상별 아이콘을 `$script:dotIcons` 캐시에 색상값(`ToArgb()`) 키로 한 번만 만들어 프로세스 수명 동안 재사용합니다. 큰 점은 서비스 상태(회색, LimeGreen, 주황, 빨강), 오른쪽 아래 배지는 Muse VM SSH 상태(파랑 연결, 빨강 끊김·갱신 멈춤, 회색 기록 없음)라 조합은 최대 12개입니다. 갱신 때마다 새 아이콘을 만들면 이전 아이콘을 버리지 않아 자원 누수가 쌓입니다.
- 메뉴: 다시 만들 때 기존 항목을 `Dispose()`한 뒤 비웁니다. `Clear()`만 하면 같은 종류의 누수가 생깁니다.
- 프로세스: `tools/silent-hub/silent-hub.lock` 파일을 `FileShare.None`으로 열어 잠금을 프로세스 수명 동안 유지합니다. 두 번째 실행은 `System.IO.IOException`을 잡아 바로 종료합니다.
- 이름 있는 뮤텍스(`Local\...`)를 쓰지 않습니다. 로그온 세션 범위라 SSH 세션에서 띄운 중복 실행이 화면 세션의 인스턴스를 보지 못해 종료되지 않는 것을 실측했습니다.
- TUI 창 싱글톤(`tray-status.ps1` `Open-Tui`·`Show-TuiWindow`·`Set-TuiWindowCentered`·`Invoke-TuiWindowForeground`): 이미 실행 중이면 새 콘솔을 띄우지 않고 `Show-TuiWindow`가 최소화(`IsIconic`)일 때만 `SW_RESTORE`(9)로 동기 복원한 뒤, `Set-TuiWindowCentered`가 새 창과 이미 떠 있는 창 모두 1번 메인모니터 `WorkingArea` 정중앙으로 현재 크기를 유지한 채 이동(`SetWindowPos`, `SWP_NOZORDER|SWP_NOACTIVATE=0x0014`; 최대화 창은 `IsZoomed`면 건드리지 않고 `tui center skipped (maximized)` 로그만 남김)하고, `Invoke-TuiWindowForeground`가 `SetForegroundWindow`를 먼저 시도한 뒤 실패하면 `AttachThreadInput`+`BringWindowToTop`+`SetForegroundWindow` 폴백(Alt 키 주입 없음, 끝나면 입력 큐 분리)으로 재시도해 결과를 `tui focused pid=` 또는 `WARN tui focus failed pid=`로 남깁니다. 창 핸들이 0이면 새 창을 띄우지 않고 `tui alive but window handle is 0, skip relaunch` 로그만 남깁니다. `ShowWindowAsync`(비동기 복원)는 복원 직후 창 사각형이 최소화 좌표로 읽힐 수 있어 쓰지 않습니다.
- 종료 시 타이머, 이벤트 감시기, NotifyIcon, 메뉴, 캐시 아이콘, 잠금을 모두 정리합니다.

## 갱신 방식

- **TUI·웹 탭별 실시간 갱신 정책의 정본은 `core_refresh.py`다**(`VIEW_REFRESH_SECONDS`·`view_refresh_seconds`·`view_needs_status`·`view_overview_max_age`·`refresh_due`). 탭별 주기는 Nexus 3초, Services 2초, Agents 2.5초, SSH·Tasks·Reason·Phones 5초이고 Storage·M11·Macros·Settings는 상태 폴링을 하지 않는다(None).
- **보이는 탭만 활성 갱신**: TUI는 지금 보이는 탭만 그 주기로 배경 상태 폴링을 돌리고(안 보는 탭으로 바뀌면 그 탭의 폴링은 멈춘다), Reason·Phones는 프레임이 자체 캐시(TTL 5초)를 읽을 때 백그라운드 갱신을 시작한다. 웹은 `/api/frame`이 기록한 현재 탭(`note_view_request`→`active_view`, 마지막 요청 15초 뒤 없음)만 탭별 주기로 스냅샷을 갱신하고, 같은 ANSI 프레임은 다시 쓰지 않는다(`lastAnsi`). 웹(`web/page_monitor.js`)은 `document.visibilitychange`로 탭이 숨겨지면 폴링 타이머(`monTimer`·`repoTimer`)를 멈추고, 다시 보이면 즉시 1회 갱신한 뒤 주기 폴링을 재개한다. 공통 제어 스크립트(`web/page_controls.js`)의 1초 그리기·2초 OpenUltron·5초 HA 폴러도 같은 방식으로 숨김 중에는 멈추고 다시 보이면 즉시 1회 갱신한 뒤 재개한다.
- **로컬 파일·로그 즉시 반영**: `ssh-status.json`은 `read_ssh_status`가 mtime·크기로 캐시해 파일이 바뀌면 즉시 다시 읽고, `tmp/logs` 로그 꼬리는 프레임마다 읽는다. **폴링 필수 소스**(SSH·Tasks·Reason·Phones·Agents)·overview는 짧은 주기 + 백그라운드 비동기 조회 + 캐시 즉시 표시를 쓰고 overview 허용 나이는 Agents 2.5초, 그 밖은 5초(`AGENTS_OVERVIEW_SECONDS`·`OVERVIEW_CACHE_SECONDS`)다(force 미지정 기본 캐시는 10초 유지).
- 기본은 이벤트 방식입니다. 감시 대상 프로세스가 뜨거나 죽으면 WMI 이벤트로 바로 갱신합니다.
- 검증 폴링을 주기마다 한 번씩 합니다. 간격은 `tray-config.json`의 `pollSeconds`로 바꾸고 기본값은 60초, `0`이면 폴링을 끕니다. 값을 바꾸면 다음 주기부터 반영됩니다.
- 설정 파일은 갱신할 때마다 다시 읽으므로, `services`에 항목을 추가하면 다음 폴링부터 표시됩니다. 프로세스 이름이 새 종류인 서비스를 추가한 경우에만 이벤트 감시를 위해 트레이 재시작이 필요합니다.
- 포트 검사는 포트가 설정된 서비스만 합니다. 프로세스는 살아 있는데 포트 응답이 없으면 반쪽 점으로 구분합니다.

## SSH 연결 상태 표시

- Muse VM에서 desktop으로 SSH가 닿는지는 desktop 혼자 알 수 없으므로, VM에서 도는 `vm-ssh-heartbeat.py`가 1분마다 장비별(desktop·nas·oracle·550xda) SSH 접속을 확인하고 결과를 desktop의 `ssh-status.json`(gitignore)에 scp로 갱신합니다. VM→desktop 경로가 끊기면 파일 갱신이 멈추므로, 오래된 파일 자체가 끊김 신호입니다.
- 판정은 트레이와 모니터가 같습니다. 파일 없음 `none`, `tray-config.json`의 `sshStatus.staleSeconds`(기본 180초 = 3회 누락)보다 오래되면 `stale`, 신선하면 desktop 항목의 성공 여부로 `ok`/`fail`입니다. 트레이 배지는 ok 파랑, stale·fail 빨강, none 회색이며, 서비스 폴링과 별도로 15초마다 상태 변화를 확인해 배지를 바꿉니다. 모니터 페이지는 장비별로 초록 연결, 빨강 실패, 회색 오래됨으로 표시합니다.
- heartbeat는 VM 재시작 시 함께 죽으므로 다시 켜야 합니다. 그 전까지는 stale로 표시되는 것이 정상 동작입니다. 장비 목록·간격·대상 경로는 스크립트 인자(`--device`, `--interval`, `--target-host`, `--target-path`)로 바꿉니다.

## 모니터 페이지 서버

- `tools/silent-hub`의 실행 로그는 스크립트·소스 폴더가 아니라 저장소 `tmp/logs/<name>.log`에 둡니다(디렉터리가 없으면 자동 생성). 회전본(`*.log.1`~`.log.3`)은 루트 `.gitignore`의 `*.log.[0-9]*`로 무시합니다.
- `monitor-server.py`는 Python 표준 라이브러리와 `tools/silent-log/silent_log.py`만 쓰는 단일 파일입니다. 콘솔 로그는 `silent_log.py`(module `silent-hub`, 파일 기록 끔)로 남기고, `tray-status.ps1`은 `tools/silent-log/silent-log.ps1`의 `Write-LogConsole`(module `silent-hub`)을 씁니다. `tray-status.ps1`이 `pythonw.exe`로 헤드리스로 함께 띄우고, 트레이 종료 시 자신이 띄운 서버만 종료합니다. 이미 포트가 응답하면 새로 띄우지 않습니다.
- 포트 8777, `0.0.0.0` 바인딩입니다. 방화벽 규칙 `silent-hub Monitor (8777)`은 셋업 모듈이 만들고 같은 서브넷(LocalSubnet)에서만 허용합니다. 관리자 권한이 없으면 셋업이 경고만 하고 넘어갑니다.
- 모든 요청에 `?t=` 토큰이 필요합니다. 토큰은 `monitor-token.txt`(gitignore)에 처음 실행 때 생성되고, 트레이 메뉴의 URL 복사·열기가 이 파일을 읽습니다. 토큰 값을 문서·커밋·채팅에 넣지 않습니다.
- 상태 판정은 트레이와 같습니다. `tray-config.json`의 `process`+`match`로 프로세스를 찾고, 포트가 있으면 응답까지 확인합니다. 상태 조회는 Win32 API(ctypes)로 프로세스 명령줄을 직접 읽어 수십 ms 안에 끝나고 1초 캐시합니다. 예약 작업 상태만 PowerShell로 15초마다 배경 갱신합니다.
- 켜기는 예약 작업 시작입니다. 작업이 Disabled면 시작 자체가 안 되므로, 켤 때만 Enable하고 시작 직후 다시 Disable해 로그인 자동 시작 설정을 원래대로 둡니다. 끄기는 예약 작업 중지 후 match 프로세스 종료입니다. 이름은 설정에 있는 것만 허용하고, 트레이 자신과 서버 자신은 대상에서 제외합니다.
- `launch`가 있는 감독형 모듈의 켜기(`core_service.start_service`)는 정지 표시(`tmp/stopped-<name>.flag`)를 지우고 끝나지 않습니다. `tray-status.ps1` `Invoke-ModuleEnsure`와 같은 명령(`pythonw`는 `Resolve-PythonExe -Windowed` 순서로 찾은 `pythonw.exe`, `powershell`/`cmd`는 `conhost.exe --headless`, 작업 디렉터리 `tools/silent-hub`)으로 직접 띄운 뒤 최대 3초 동안 포트·`match` 프로세스를 확인해 `started`/`already-running`을 돌려줍니다. 이미 살아 있으면 다시 띄우지 않고, 실행 오류·즉시 종료·포트 미응답·확인 시간 초과는 트레이 감독 실행 여부와 함께 `RuntimeError`로 올려 TUI·웹·CLI가 이유를 표시하게 합니다(조용한 `started` 금지).
- API는 `GET /`(모바일 페이지), `GET /api/status`, `POST /api/start`, `POST /api/stop`, `GET /api/m11/list`, `GET /api/m11/preview`, `GET /api/m11/agents`, `POST /api/m11/copy`·`/api/m11/move`·`/api/m11/rename`·`/api/m11/mkdir`·`/api/m11/delete`, `POST /api/m11/agent`, `GET /api/macros`, `POST /api/macros/<name>/run`, `GET`/`POST /api/settings`, `GET`/`POST /api/theme`, `GET`/`POST /api/voice`, `GET`/`POST /api/chat`(조회·전송), `GET /api/frame`, `GET /api/repo-size`, `GET /api/resources`입니다. 페이지는 외부 리소스 없이 인라인 CSS/JS만 쓰고 5초마다 새로고침합니다.
- **요청 경계**: 핸들러 소켓 타임아웃은 15초(`REQUEST_TIMEOUT_SECONDS`, 장기 스트림·SSE 라우트 없음)이고, `read_json()`은 `Content-Length`를 검증해 256 KiB(`MAX_BODY_BYTES`, remote-mcp와 동일) 초과는 본문을 읽기 전에 413, 비숫자·음수 등 잘못된 값은 400으로 거부합니다(읽기 자체가 타임아웃되면 408). 인증이 필요한 POST 라우트(`/api/settings`·`/api/theme`·`/api/voice`·`/api/start`·`/api/stop`·`/api/update`·`/api/media-key`·`/api/muse-send`·`/api/page/action`·M11 쓰기·에이전트)는 `read_json()`보다 먼저 `authenticated(query)`를 검사하고, 본문을 읽지 않은 채 응답하면 HTTP/1.1 연결을 `Connection: close`로 닫습니다(`POST /api/macros/<name>/run`은 `apply` 여부를 본문에서 정하므로 예외 — Origin·이름 검사 뒤 상한 있는 본문을 읽고 apply면 `authenticated`, dry-run이면 `read_allowed`). GET 라우트 예외는 기존 응답 형식(500 JSON, `/api/ultron/history`는 200 빈 목록)을 유지하면서 `silent_log.log("error", …, error=core.error_summary(exc))`로 마스킹한 오류를 남기고, 울트론 연결 거부(서비스 꺼짐)만 `debug`로 구분합니다.

## 저장소 용량 서브기능

- `core_repo_size.py`는 Python 표준 라이브러리만 쓰는 단일 파일이며 `core.py` 파사드 밖에서 `tui_repo._load_repo_size_module()`이 importlib으로 직접 불러옵니다. 깊이는 사용자가 실행할 때 정하는 값(`--depth N|all`, 생략 시 무제한)이며 코드에 상한을 두지 않습니다. 화면 정본은 독립 `Storage` 탭(TUI `render_repo_size_frame`·웹 `#storage` 저장소 브라우저·`GET /api/frame?view=storage`, 진입은 `d`·`/storage`·`/용량`, 하위 호환 `/repo`·`/disk`·`/디스크`·`?view=repo`)이며, 윈도우 트레이의 구 `Repository size` 서브메뉴와 그 스크립트 호출은 없앴습니다. (스크립트 자체는 `monitor-server.py`·`tui.py`·웹이 계속 쓰므로 남깁니다.)
- `.git` 히스토리는 작업트리 트리에서 빼고 따로 표시합니다. 사용자가 `.git` 자체를 경로로 지정하면 그대로 보여줍니다.
- 표시량은 깊이가 아니라 `--top`(단계별 상위 N개, 기본 10)과 `--min-ratio`(전체 대비 % 미만 접기, 기본 1)로 조절하고, `--all`이면 둘 다 끕니다. 심볼릭 링크는 따라가지 않습니다.

## 메뉴 테마

테마는 실행 환경을 보고 그 환경의 UI로 표시합니다. 빌드 번호로 Windows 11(22000 이상)·Windows 10(10240~21999)을 구분해 각 버전의 색상표·폰트·여백을 쓰고, 라이트/다크는 시스템 설정(`AppsUseLightTheme`)을 따릅니다. 그보다 오래된 환경은 기본 WinForms 모양을 그대로 둡니다. 서브메뉴 드롭다운은 별도 `ToolStripDropDownMenu`라 렌더러·색상을 상속하지 않으므로, 테마 적용은 최상위 항목만이 아니라 드롭다운까지 재귀로 걸어야 합니다. 새 메뉴·서브메뉴를 추가하면 다크 모드에서 글자가 읽히는지 스크린샷으로 확인합니다. 위치·표시 문제는 추측으로 고치지 말고 좌표·상태 로그를 먼저 넣어 실측한 뒤 수정합니다. 가설 수정이 한 번 실패하면 다음 수정 전에 반드시 계측부터 합니다.

## 재시작 클릭 권한

관리자 셋업이 등록한 예약 작업은 소유자가 Administrators이고 사용자 본인에게는 읽기(FR)만 있어, 일반 권한으로 도는 트레이가 클릭으로 활성화·시작하면 액세스 거부로 실패합니다. 감시 대상 작업에는 사용자 본인에게 전체 권한(FA) ACE를 부여해야 합니다. COM `Schedule.Service`의 `SetSecurityDescriptor`는 flags `0`으로 전체 SDDL을 넘겨야 동작합니다(flags `4`는 매개 변수 오류). 클릭·시작·실패는 헤드리스 콘솔 대신 `tmp/logs/tray-events.log`(gitignore)에 남깁니다.

## 재시작 경로 계약

- 트레이 재시작의 정본은 `restart-hub.ps1` 한 곳이다. 종료는 `tmp/tray-exit.flag`(저장소 루트 `tmp/`)로 공식 요청하고, 예약 작업이 `MultipleInstances=IgnoreNew`라서 이전 인스턴스가 `Running`이거나 싱글톤 락을 쥐고 있으면 새 시작이 무시되므로 반드시 이전 인스턴스가 끝나기를 기다린 뒤 시작합니다. `platform_ops.restart_tray`(Windows), 트레이 메뉴(`Invoke-HubRelaunch`), 웹 `POST /api/update`가 모두 이 스크립트를 호출합니다.
- 트레이 Job Object는 `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`와 함께 `JOB_OBJECT_LIMIT_BREAKAWAY_OK`(`0x00000800`)를 켜야 합니다. `/api/update`가 `CREATE_BREAKAWAY_FROM_JOB`으로 띄우는 재시작 도우미가 트레이 종료 시 Job 정리에서 함께 죽지 않습니다. 이 플래그가 없이 고정 대기(`Start-Sleep -Seconds 2`) 뒤 `Start-ScheduledTask`를 부르는 재시작 명령을 다시 넣지 않습니다.
- 트레이 메뉴·자동 업데이트 재시작의 도우미는 자식 프로세스가 아니라 별도 예약 작업 `silent-hub-restart`로 띄웁니다(`Invoke-HubRelaunch`). 트레이 자신은 예약 작업 Job 안에 있어 `CREATE_BREAKAWAY_FROM_JOB`이 거부되고(win32=5, 2027-01-02 실측), 자식 도우미는 트레이 종료와 함께 죽어 허브가 돌아오지 않습니다. 도우미 시작에 실패하면 트레이를 종료하지 않고 알림 정본으로 알립니다. 셋업(`setup-silent-hub.ps1`)이 이 작업을 등록하고 `tray-config.json` `exemptTasks`에도 넣습니다.
- 오류·알림 정본은 `Show-TrayNotice` 하나입니다: 로그(`tmp/logs/tray-events.log`) 기록 + 트레이 풍선 알림을 함께 하고, 포커스를 뺏는 창(메시지 박스·오류 폼)은 쓰지 않습니다. 트레이 밖 오류(`tools/silent-log/show-silent-error.ps1`)는 로그와 함께 `tmp/tray-notice-queue.jsonl`에 넣고 트레이 타이머가 읽어 같은 정본으로 표시합니다. MCP 연결·해제 알림도 같은 정본을 씁니다: `remote-mcp`가 `tmp/mcp-session-event.json`에 단조 증가 `seq`와 문구를 쓰면 트레이 1초 타이머의 `Invoke-McpSessionNotice`가 새 `seq`만 골라 `Show-TrayNotice`로 한 번 띄우고, 트레이 시작 시 현재 `seq`를 기준선으로 잡아 이전 이벤트를 다시 울리지 않습니다. 풍선 API(`ShowBalloonTip`)는 정본 함수 안에만 둡니다.

## 감시 목록 유지

Windows Sandbox는 상시 감독 서비스가 아니므로 `tray-config.json`의 `services`(트레이 메뉴·감독 대상)에 넣지 않습니다. 상태는 `core.build_status`의 별도 `sandbox` 키(`core_service.sandbox_entry`)로만 싣고, TUI·웹 Services 탭 맨 아래 실행 항목(`Enter` → `core.start_sandbox` → 예약 작업 `Sandbox`)으로만 보여 줍니다. 이미 실행 중이면 창을 건드리지 않고 `already-running`을 반환하며, 종료는 TUI에서 하지 않습니다.

헤드리스 상시 서비스나 로그인 예약 작업을 새로 만들면 같은 작업에서 `tray-config.json`의 `services`에 추가합니다. 상시 서비스가 아닌 1회성·주기 실행 작업은 `exemptTasks`에, 아직 가동하지 않는 Slack 브리지는 `exemptSources`에 이유와 함께 적습니다. `.githooks/check-tray-services.sh`가 `tools/slack-*/run*.ps1` 실행기와 예약 작업 등록 스크립트를 대조해, 목록에도 예외에도 없는 항목이 있으면 커밋과 CI를 막습니다.

## 음성 캡션 공유 계약

- 음성 캡션의 정본은 `core_voice.py`의 캡션 계약(`CAPTION_STAGES`·`CAPTION_TTL`·`format_caption`·`format_caption_elapsed`·`write_voice_caption`/`read_voice_caption`/`clear_voice_caption`)과 공유 파일 `tmp/voice-caption.json`이다. `wakeword.py`의 `set_stage`가 `stage`·`speaker`·`text`로 기록하고, 윈도우 오버레이 `control-chat-ui/caption.ps1`(인자 `-StatePath`·`-ParentPid`, 상태 파일에서 `label`·`tone`·`expires_at`을 읽음)과 TUI 캡션(`tui.render_nexus_frame` → `core.voice_caption`)이 같은 기록을 읽는다. MCP 캡션(`remote-mcp/mcp_caption.py`)은 같은 기록에 `info`(접속 위치·경과 시간)와 `meta`(source·since·token)를 더한다.
- 문구·발화자 접두사·추가 정보(`info`)·최대 길이(`CAPTION_MAX_CHARS`=64)·줄바꿈 정규화·단계별 표시 시간·점 색(`recording` 톤=빨강: 음성 녹음 중 + MCP 활성/요청 중 `CAPTION_RED_STAGES`)·경과 시간 표기(`12s`·`3m 20s`·`1h 05m`)를 `wakeword.py`나 `caption.ps1`, `tui.py`에 따로 적지 않는다. 새 단계는 `CAPTION_STAGES`/`CAPTION_TTL`에만 추가한다. MCP 캡션의 접속 IP는 로컬/Tailscale/LAN/원격으로 구분하고 호스트 식별 부분을 가려 최소 표기하며(`mcp_caption.py`), 토큰·인증 헤더·요청 본문은 절대 넣지 않는다.
- TUI 캡션 줄은 `tui.nexus_caption_layout`이 스펙트럼·SYS 패널·시계·진단·힌트 줄을 피해 정하고 다른 오버레이들 뒤에 마지막으로 그린다. Nexus 캡션은 문구 앞에 신호등 `●`을 붙이고 `core.caption_signal(stage)`로 색을 정한다(`red`: 녹음·MCP 활성/요청 중 빨간 녹화등, `idle`: MCP 연결 해제 회색, 그 밖은 초록, 캡션 없음은 꺼짐). `caption.ps1`은 UTF-8 BOM + CRLF를 유지하고, 포커스 없음(`ShowWithoutActivation`·WS_EX_NOACTIVATE)과 클릭 통과(WS_EX_TRANSPARENT)를 핸들 생성 시점에 정한다.
- 캡션 오버레이는 캡션마다 새로 띄우지 않고 한 프로세스를 재사용한다. `core.spawn_caption_window()`는 PID 파일(`tmp/voice-caption.pid`) mtime 하트비트가 신선하고 프로세스가 살아 있으면 새로 띄우지 않으며, 멈춘 이전 오버레이 정리만 백그라운드 스레드에서 한다. 오버레이는 150ms 간격으로 `tmp/voice-caption.json`을 감시해 문구·점 색을 바꾸고 만료되면 숨으며, 1초마다 PID 파일 mtime을 하트비트로 갱신하고 부모 PID(`-ParentPid`/`--parent-pid`)가 끝나면 종료한다. `stop_caption_window()`는 기존처럼 PID 트리를 닫고 PID 파일을 지운다.
- MCP 세션 전환 알림 계약은 `core_voice.py`의 `MCP_SESSION_EVENT_FILENAME`·`MCP_SESSION_EVENT_KINDS`·`read_mcp_session_event`/`write_mcp_session_event`와 공유 파일 `tmp/mcp-session-event.json`이다. `remote-mcp/mcp_caption.py`의 `_emit_event`가 새 세션 `initialize`(`connected`)와 알던 세션 `DELETE`(`disconnected`)에만 `seq`를 1씩 올려 원자적으로 쓰고, `tools/call` 종료·1초 경과 시간 갱신 틱은 쓰지 않는다. 문구는 캡션과 같은 `format_caption`·마스킹을 쓰고 토큰·인증 헤더는 넣지 않는다. `caption_enabled: false`면 이 파일도 쓰지 않는다.

## 뮤즈 음성 토글 매크로 (`control-chat-ui/muse-voice-toggle.ps1`)

- Windows 전용 실행 도우미다(`setup-` 아님). `-Action toggle|start|stop|inspect|status`, 기본 `toggle`. 상태 파일은 `tmp/muse-voice-state.json`이며 임시 파일(`"$Path.$PID.tmp"`)에 UTF-8(BOM 없음)으로 쓰고 `Move-Item -Force`로 교체한다. `stateTtlSeconds`(기본 120)를 넘긴 `recording` 상태는 만료해 `idle`로 본다.
- 프로필은 `control-chat-ui/profiles/muse.json`을 그대로 읽어 창 탐색(`process_name_regex`·`window_title_regex`)과 실행(`launch_uri`, 없으면 `package_name`의 MSIX `PackageFamilyName!ApplicationId` → `shell:AppsFolder\...`)에 쓴다. UIA 트리는 `control_chat_ui.ps1`과 같이 WebView2 자식 HWND(`Chrome_RenderWidgetHostHWND`)와 `msedgewebview2.exe` 렌더 호스트를 함께 읽는다.
- 창 처리: 최소화는 `ShowWindow(hwnd, 9)`로 복원하고, `IsZoomed`면 중앙 이동을 건너뛰며(`center skipped (maximized)`), 아니면 1번 메인모니터 `WorkingArea` 정중앙으로 `SetWindowPos(..., 0x0014)` 이동한다. 전면 표시는 `SetForegroundWindow` → `ForceForeground`(`AttachThreadInput`+`BringWindowToTop`+`SetForegroundWindow`) 폴백이다.
- 셀렉터 오버라이드는 `tmp/muse-voice-config.json`의 `micButton`·`stopButton`·`sendButton`(필드 `automation_id_regex`·`name_regex`·`help_text_regex`, OR 매칭, 잘못된 정규식·빈 셀렉터는 오류)이다. 보이는(`BoundingRectangle` 크기 > 0) `Button`만 후보로 센다. `sendButton` 기본값은 `^trailing$`(`backends/legacy_focus.ps1`이 누르는 전송 버튼 근거). `stopButton`이 없으면 `stopReclickMic`가 참일 때만 마이크 버튼을 재클릭하고 아니면 오류다.
- `micButton` 미설정 시 `AutomationId`·`Name`·`HelpText`에서 `mic|마이크|voice|음성|record|녹음` 후보를 찾아 정확히 1개일 때만 클릭한다. 0개/복수면 추측 클릭하지 않고 `-Action inspect`를 안내하는 오류를 낸다. `-Action inspect`는 실행 중인 뮤즈 창의 보이는 `Button`을 `AutomationId`·`Name`·`HelpText`·`BoundingRectangle`·`Enabled`·`Match` 표로 출력한다.
- 로깅은 `tools/silent-log/silent-log.ps1`의 `Write-LogConsole`·`Write-LogfmtFile`(`tmp/logs/muse-voice-toggle.log`), 오류 저장소는 `hub-errors.ps1`의 `Write-HubError`/`Clear-HubError`(`source = muse-voice-toggle`)를 쓴다. `Local\silent-hub-muse-voice-toggle` 뮤텍스로 동시 실행을 막는다. 실패 시 진행 단계에 맞는 상태(`start`는 마이크 클릭 전 `idle`, `stop`은 녹음 종료 클릭 뒤 `idle`)로 복구하고 `lastError`를 남긴다.
- `tray-status.ps1` 전역 단축키 연결은 이 PR에서 하지 않았다(같은 파일을 수정 중인 `mcp_toast` 작업과 충돌을 피하려고 별도 후속 이슈로 분리). `macros.example.json`의 `muse-voice-toggle`은 예시 엔트리다.
- 테스트는 `tools/silent-hub/tests/test_muse_voice_toggle.py`(정적 회귀), Windows 실기 확인은 별도 이슈 체크리스트를 따른다.

## 웹 위젯 창·유튜브 공용 실행 경로

- Chrome 위젯 창(`--app=`)·탭 탐색과 포커스 이동은 `platform-windows/web-widget.ps1`(`Find-WebWidgetWindow`·`Select-WebWidgetWindow`), 창 열기는 `platform-windows/open-web-widget.ps1` 한 곳만 쓴다. Home Assistant(`home-assistant/open-ha-widget.ps1`)와 YouTube(`youtube/youtube-singleton.ps1`)가 이 실행기를 거친다. 새 창 기본값은 세로 폰 해상도 `390×844`이고 1번 메인모니터 `WorkingArea` 정중앙(`--window-position`)에 연다.
- `youtube-singleton.ps1`의 `play`/`on`/`toggle`과 `widget` 모드는 유튜브 창이 없을 때 모두 `open-web-widget.ps1 -Url <youtube.url> -TitlePattern 'YouTube' -MatchTab`로 세로 Chrome 앱 창을 연다. `Start-Process $Url`로 기본 브라우저의 일반 Chrome 창·탭을 여는 경로를 다시 만들지 않는다.

## 기존 기능 유지

- 새 백엔드·연동을 붙일 때 기존 빌트인 기능(웨이크워드, 상태 파일, 진단 등)을 변형·왜곡·삭제하지 않는다. 새 경로는 별도 모듈로 추가하고, 기존 경로의 동작·형식·기본값은 그대로 둔다. (2026-12-31 지시)
- GLaSSIST 상태 연동은 `glassist_state.py`가 애니메이션 웹소켓(`ws://127.0.0.1:8766`)을 구독해 `voice-state.txt`와 `tmp/voice-diagnostics.json`에 쓰는 별도 경로다. 활성 음성 백엔드가 `glassist`일 때만 연결하고(`builtin`이면 연결을 시도하지 않고 30초마다 다시 확인), 연결 실패는 5초에서 60초까지 백오프로 재시도한다. 빌트인 웨이크워드가 같은 파일을 쓰는 기존 경로는 건드리지 않는다.
