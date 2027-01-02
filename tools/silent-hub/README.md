# silent-hub

컴퓨터에 로그인할 때 자동으로 켜지는 백그라운드 프로그램들이 잘 돌고 있는지, 작업 표시줄 오른쪽 아이콘 하나로 보여 줍니다. 별도 창은 띄우지 않습니다.

## 표시

- 아이콘 색: 전부 정상이면 초록, 일부만 정상이면 주황, 전부 멈추면 빨강입니다.
- 아이콘 오른쪽 아래 작은 점은 Muse VM에서 이 컴퓨터로 SSH 연결이 닿는지를 보여 줍니다. 파랑이면 연결됨, 빨강이면 끊김(또는 갱신 멈춤), 회색이면 기록 없음입니다.
- 아이콘에 마우스를 올리면 정상인 프로그램 수와 SSH 상태가 보입니다. 오른쪽 클릭 메뉴의 `🔌 SSH 연결 상태`에서는 장비별(desktop·nas·oracle·550xda) 연결 여부와 마지막 확인 시각을 볼 수 있습니다.
- 아이콘을 오른쪽 클릭하면 메뉴 맨 위에 실행 중 개수 요약(`실행 중 N / 전체 M`)이 나오고, 이상이 있는 프로그램만 경고로 표시됩니다. 멈춘 프로그램, 켜져 있는데 포트 응답이 없는 프로그램, 실패한 예약 작업이 경고 대상입니다.
- 프로그램별 상태·응답 여부·켜진 지 얼마나 됐는지는 TUI와 웹 화면의 `Services` 탭에서 봅니다.
- 경고로 표시된 멈춘 프로그램은 클릭하면 다시 켜집니다. 다시 켤 수 있는 예약 작업이 없는 프로그램은 경고만 보입니다.
- 오류나 알림이 생기면 기록 파일에 남기는 것과 함께 작업 표시줄 아이콘 옆에 작은 알림(풍선)으로 알려 줍니다. 화면을 가로채는 창은 띄우지 않습니다. 업데이트·재시작 뒤에는 아이콘 프로그램이 스스로 다시 켜집니다.
- 트레이 메뉴 `🧩 레이아웃 바로잡기`(또는 전역 단축키 `Ctrl+Alt+W`)는 PowerToys 작업 세트 `work-set`의 창을 저장된 위치·크기로 되돌립니다. 실행 중에는 트레이 아이콘 색이 바뀌고 툴팁과 메뉴 항목이 스피너(`⠋ 레이아웃 정렬 중...`)로 바뀌며 메뉴 항목은 비활성화됩니다. 보통 1~2초에 끝나고 3초 이상 걸리면 알림이 한 번 뜨며, 실패하면 이유를 알려 줍니다. 실행 중 다시 누르면 중복 실행하지 않습니다.

지금 지켜보는 프로그램은 Freebuff Bridge, agent-bridge, PhoneBox NAS Tunnel, pickle@remote-bridge, Hermes Gateway, Slack Relay Cline Bridge, Slack Relay Bridge, Happy CLI Daemon, AgentPeerChat Relay입니다. 목록은 `tray-config.json`에서 바꿀 수 있습니다.

## 동작 방식

- 프로그램이 켜지거나 꺼지면 바로 표시를 갱신합니다.
- `tray-config.json`의 `services`에서 `launch`가 있는 프로그램은 트레이가 직접 띄우고, 주기 확인 때마다 살아 있는지 살펴 죽어 있으면 다시 띄웁니다. 실행 중 판정은 `process`(실행 파일 이름, `python`/`pythonw`는 둘 다 인정)와 `match`(명령줄에 들어 있어야 하는 글자)를 모두 만족하는 프로세스가 있거나, `port`가 설정된 프로그램은 그 포트가 응답할 때입니다. TUI·웹·CLI에서 멈춘 `launch` 프로그램을 켜면(`start_service`) 정지 표시를 지우고 트레이와 같은 방식으로 직접 띄운 뒤(작업 디렉터리 `tools/silent-hub`, `conhost.exe --headless` 또는 `pythonw`) 짧게(3초 안) 프로세스·포트가 살아나는지 확인합니다. 이미 살아 있으면 다시 띄우지 않고 `already-running`을 돌려주며, 실행 오류·즉시 종료·포트 미응답·확인 시간 초과·트레이 미실행은 이유를 담은 오류로 알립니다.
- `dependsOn`에 상위 프로그램 이름을 적은 하위 프로그램(예: `slack@agent-bridge`)은 상위 `agent-bridge`가 꺼져 있으면 자기 프로세스가 살아 있어도 정상(`* OK`)이 아니라 `! WARN`과 `· 상위 꺼짐 (<상위명>)`으로 표시됩니다.
- 그와 별도로 1분에 한 번씩 상태를 다시 확인합니다. 확인 간격은 `tray-config.json`의 `pollSeconds`로 바꿀 수 있고, `0`으로 두면 주기 확인을 끕니다. 바꾼 값은 다음 확인부터 반영됩니다.
- 지켜보는 프로그램 목록을 바꾸면 다음 확인부터 표시됩니다. 처음 보는 종류의 프로그램을 추가한 경우에만 아이콘 프로그램을 다시 켜야 합니다.

## 화면 구성 (TUI·웹 공통)

콘솔의 `tui.py`와 모니터 서버가 `/tui`로 서빙하는 웹 페이지는 같은 화면을 씁니다. 화면은 `core.VIEW_ORDER` 정본 순서인 11탭 `Nexus` → `Services` → `Storage` → `SSH` → `Tasks` → `Agents` → `Reason` → `Phones` → `M11` → `Macros` → `Settings` 순서로 돌고, 끝에서 다음으로 넘기면 처음으로 돌아옵니다. 화면 전환키는 기본 `←`/`→`이고 `tray-config.json`의 `tui.keybindings`로 바꿉니다.

| 화면 | 무엇을 보여 주나 | 들어가는 곳 |
| --- | --- | --- |
| `Nexus` | 음성 HUD와 `agent-bridge` 채팅 | TUI 첫 화면 · 웹 첫 탭 · 화면 전환키 |
| `Services` | 지켜보는 프로그램 목록·상태·제어. 상단 1줄 요약(`UP`/`WARN`/`DOWN`·CPU/RAM·SSH·IME·업데이트 배지), 필터(`/`), 로그 꼬리 5줄(`l`, 저장소 `tmp/logs/*.log` 최신) | 화면 전환키 · Nexus 채팅에서 `/monitor`(구 Monitor 탭은 Services로 흡수) · 웹 `Services` 탭 |
| `Storage` | 저장소 폴더별 용량(독립 탭) | 화면 전환키 · Services에서 `d` · Nexus 채팅에서 `/storage`·`/용량`(`/repo`·`/disk`·`/디스크` 하위 호환) · 웹 `Storage` 탭 |
| `Reason` | Reason Network에 연결된 장비·에이전트와 온라인/오프라인·`unreachable`·`push`/`pull` 상태 | TUI `Reason` 탭 · 웹 `Reason` 탭 |
| `Phones` | 무선·USB 안드로이드 폰 목록(연결 상태)과 선택 연결(scrcpy 창 열기) | TUI `Phones` 탭 · 웹 `Phones` 탭 |
| `M11` | Mdir III 스타일 파일 탐색(TUI 단일 창 다중 열 그리드, 웹 듀얼 패널)·안전 쓰기(복사·이동·폴더·삭제 확인)·CLI 에이전트 연동 | TUI `M11` 탭 · 웹 `M11` 탭 |
| `Macros` | 등록된 키보드 매크로 목록·설정 검증 상태와 안전한 dry-run 미리보기(실제 입력은 확인 후) | TUI `Macros` 탭 · 웹 `Macros` 탭 |
| `Settings` | 테마·음성 백엔드·화면 전환키·코드레인 기본값·인증 통합 설정 (TUI에서도 테마·코드레인·음성 백엔드·전환키를 바로 바꿈) | 웹 `Settings` 탭 · TUI `Settings` 탭 |

탭은 `Nexus` · `Services` · `Storage` · `SSH` · `Tasks` · `Agents` · `Reason` · `Phones` · `M11` · `Macros` · `Settings` 열한 개입니다 — 순서는 `core.VIEW_ORDER` 하나가 정본이고 웹 탭 버튼·`SS["views"]`·숫자키(웹 `1~11`, TUI `1~9`)·TUI 탭 바·`←`/`→` 순환이 모두 여기서 파생됩니다. 구 `Monitor` 탭의 서비스 목록·요약·필터·업데이트 배지·로그 꼬리·SSH 요약은 `Services` 탭 하나로 합쳤고, 숨어 있던 저장소 용량 화면은 `Storage` 독립 탭으로 되살렸습니다. 옛 이름(`main`·`monitor`→`services`, `repo`·`repo_size`→`storage`)은 `core.VIEW_ALIASES` 별칭으로 계속 동작합니다. 독립 채팅 탭은 없앴고 채팅은 `Nexus` 패널에만 있습니다. 구 GUI 모니터 탭의 기능은 `Services`·`Settings` 탭에 있습니다.

### 공통 앱 쉘 (3단 / 확장형 4단)

콘솔 TUI 화면(Nexus·Services·Storage·SSH·Tasks·Agents·Reason·Phones·M11·Macros·Settings)은 공통 앱 쉘로 감쌉니다. 기본은 **4단(메뉴바 + 탭 바 + 본문 + 상태표시줄)**이고, `tray-config.json`의 `tui.shell.menuBar`를 `false`로 바꾸면 **3단(탭 바 + 본문 + 상태표시줄)**으로 바로 전환됩니다.

| 단 | 구성 | 켜는 법 |
| --- | --- | --- |
| 4단 (기본) | 메뉴바 + 탭 바 + 본문 + 상태표시줄 | `tui.shell.menuBar: true` (기본값) |
| 3단 | 탭 바 + 본문 + 상태표시줄 | `tui.shell.menuBar: false` |

- **좌표 정본 `app_shell_layout(width, height, *, show_menu_bar=False, show_tab_bar=True, show_status_bar=True)`**: `menu_row`·`tab_row`·`content_top`·`content_height`·`status_row`·`tabs`(각 `{view, label, x0, x1}` 클릭 히트박스)를 반환합니다. `menu_row` 슬롯이 이미 계산돼 있어 `tui.shell.menuBar`만 켜면 레이아웃을 다시 쓰지 않고 4단으로 바뀝니다.
- **렌더 `render_app_shell(...)`**: 켜진 줄만 그려 정확히 `height`줄·`width`칸 안에 맞춥니다. 1행 메뉴바는 `File  View  Theme  Voice  Help` 라벨과 오른쪽에 버전(`core.get_version()`)·현재 일시(`YYYY-MM-DD HH:MM`)를 보여 줍니다(가짜 드롭다운 없음). 탭 바는 `[Nexus] │ Services │ Storage │ SSH │ Tasks │ Agents │ Reason │ Phones │ M11 │ Macros │ Settings`이고 활성 탭은 `[ ]`로 강조합니다. 폭이 좁으면 짧은 라벨로 자동 축약하고, 헤더는 일시를 먼저 지키고 버전을 빼거나 클립해 넘침이 없습니다. 하단 상태표시줄은 `◀/▶ 전환 · 1-9 탭 · {state} · {theme} · {voice} · {HH:MM}`입니다(TUI 숫자키 `1~9`가 바로 가는 탭 범위로, `min(9, APP_SHELL_TABS 길이)`로 계산합니다. 10·11번째 탭은 `←`/`→`·탭 클릭으로 갑니다. 오류 정본(`build_status`의 `errors`, `core_errors.status_errors()`)이 비어 있지 않으면 상태표시줄 앞쪽에 `! 오류 N (최근 source)`가 붙습니다).
- **탭 클릭 `app_shell_click_tab(col, row, layout)`**: 탭 바의 0-based 열·행이 히트박스 안이면 해당 `view`를 반환합니다. TUI는 이 결과로 모든 탭(`Nexus`·`Services`·`Storage`·`SSH`·`Tasks`·`Agents`·`Reason`·`Phones`·`M11`·`Macros`·`Settings`)을 바로 전환합니다(`Settings`는 `W`/`S`·`↑`/`↓`·`j`/`k` 선택·`Enter`/`Space`로 테마·코드레인 기본값·음성 백엔드·전환키를 바꾸고, `r`로 설정값(`tmp/tui-state.json` 우선, 기본값 `tray-config.json`)을 다시 읽으며, `Esc`/`q`로 Services로 돌아갑니다. 결과나 실패 안내는 화면 안에 보여 줍니다).
- **숫자키 `1~9`**: 콘솔 TUI는 `1`~`9`로 앞의 아홉 탭(`Nexus`~`M11`)을 바로 엽니다(웹은 숫자키 `1~11`). `Tab`/`Shift+Tab`은 다음/이전 탭으로 전환합니다(Nexus의 채팅 입력 포커스와 M11 Inner 입력·모달 안에서는 각 화면의 `Tab` 동작을 유지). 탭의 `message`/알림(`테마: ega`, `설정 실패: …`, `스크린세이버 종료`, M11 안내)은 Settings 탭은 값 목록 아래, 페이지·Macros·M11·Storage는 하단/상태 안내 줄에, Nexus는 상태표시줄에 보입니다.
- **키 힌트 정본(`tui_keys.py`)**: 모든 탭 하단 안내는 `tui_keys.CONTROL_KEYS`(공통 제어키)와 `TAB_EXTRA_KEYS`(탭별 추가·재정의)에서 `format_key_hints(tab, mode, width)`로 생성하며 표기를 `[Key] Label` 꼴로 통일합니다. 터미널 폭을 넘으면 낮은 우선순위 항목부터 압축(`W/S`)·생략하고, 탭 전용 키가 생략되면 도움말 표시(`[?] 도움말`, M11은 `[F1] 도움말`)로 안내합니다(단어 중간 잘림 없음). `?`(M11은 Inner에서 `F1`)를 누르면 정본 표의 전체 키 안내를 오버레이로 보여 줍니다. Services 행의 PID 꼬리도 남은 폭에 맞춰 `PID 17828,32712 +2`처럼 묶거나 생략하고, 줄이 넘치면 끝에 `…`를 붙입니다.
- **두 단계 포커스(Shell ↔ Inner, M11)**: 기본 Shell 포커스에서는 어느 탭에서나 `←`/`→`·`Tab`/`Shift+Tab`·숫자 `1`~`9`가 똑같이 탭을 바꾸고 `Esc`/`q`는 Services로 돌아갑니다(탭별 예외 없음). `M11`에서 `Enter`를 누르면 Inner 포커스로 들어가 그때만 `←`/`→` 그리드 이동·`F1`~`F12`·`Space`·`Bksp`/`h`·`l`·`*`·`[`/`]`·`b` 같은 M11 키가 동작합니다. `Esc`는 모달·오버레이가 열려 있으면 먼저 닫고, 다시 누르면 Inner → Shell로 돌아옵니다. Shell은 `SHELL · [Enter] 조작 진입` 배지와 기본 테두리, Inner는 `M11 · [Esc] 허브로` 배지와 강조 테두리로 구분합니다.
- 좌표와 테마는 활성 탭과 무관하게 고정됩니다(활성 `[label]`과 비활성 ` label `은 같은 폭). 스크린세이버(코드레인)는 앱 쉘 없이 전체 화면으로 그립니다.

### Nexus (음성 HUD + 채팅)

- 화면 대부분이 음성 HUD입니다. 코드 레인·중앙 뉴럴 오브·음성 상태(`IDLE`/`LISTENING`/`PROCESSING`)를 보여 줍니다. VUI 아래쪽에는 스크린세이버 전용 키 안내를 그리지 않고, 채팅 입력줄 오른쪽의 `[클릭] 채팅 포커스 · [m] 모니터 · [r] 레인` 힌트가 키 안내를 맡습니다.
- 채팅창은 입력 포커스가 있을 때만 펼쳐 보이고, 바깥 클릭 등으로 포커스가 풀리면 1줄 바(기존 최소화 상태)로 자동 접힙니다. 1줄 바 클릭·`Enter`·`/`로 포커스를 잡으면 다시 펼쳐집니다(`Tab`/`Shift+Tab`·숫자 `1`~`9`·`←`/`→`는 블러 상태에서 다른 탭과 같은 탭 전환, `q`는 Services 복귀). 제목줄의 `[_]`/`[□]` 버튼으로도 접고 펼칠 수 있고, 접히면 VUI가 화면 전체를 씁니다.
- 채팅창 높이 조절: 채팅창 맨 윗줄 경계선(제목줄, `[_]` 버튼 3칸 제외)을 마우스로 드래그하면 높이가 실시간으로 바뀌고 버튼을 떼면 `tmp/tui-state.json`의 `chatHeight`에 저장됩니다 (추적 설정에 넣지 않음). 슬래시 명령 `/height <N>`·`/높이 <N>`(4줄 이상, 상단 VUI 최소 6줄 여유)은 즉시 적용·저장, `/height auto`·`/height reset`은 자동 높이(높이의 24%, 최소 5줄)로 되돌리고 `null`을 저장합니다. 웹 Nexus도 같은 명령과 경계선 마우스 드래그(상단 경계선을 잡고 위/아래로)와 `/api/frame?ch=<N>`·`POST /api/settings {"chatHeight": N}`을 지원합니다.
- 채팅 입력란을 클릭하면 입력 포커스를 얻고, 채팅창 바깥(VUI)을 클릭하면 포커스가 풀리며 1줄 바로 접힙니다. 포커스가 풀린 상태에서는 `m`(Services 이동), `r`(코드레인 켜기/끄기), `←`/`→`·`Tab`/`Shift+Tab`·숫자 `1`~`9`(탭 전환), `q`(Services 복귀)가 바로 동작합니다. 포커스가 있을 때는 `Tab`이 포커스/접힘 토글이고 숫자·문자는 채팅 입력으로 들어갑니다.
- 슬래시 명령: `/monitor`·`/mon`·`/모니터` → `Services` 탭, `/storage`·`/용량`(하위 호환 `/repo`·`/disk`·`/디스크`) → `Storage` 탭, `/rain`·`/레인` → 코드레인 켜기/끄기, `/sys`·`/리소스` → SYS 리소스 패널 접기/펼치기, `/theme`·`/테마 [이름]` → 테마 전환(이름 생략 시 목록), `/height`·`/높이 <N|auto|reset>` → 채팅창 높이 조절.
- 보낸 메시지는 `core.send_agent_chat()`이 agent-bridge 채팅 API로 보내고 답장을 채팅창에 붙입니다. TUI와 웹이 같은 함수를 씁니다.
- 최근 대화(최대 100줄)는 `tmp/nexus-chat.jsonl`에 영속 저장됩니다(`core_chat.py` 정본, 최대 200항목 유지·원자적 `os.replace` 기록·비밀값/토큰 마스킹). TUI 재기동이나 웹 페이지 새로고침·탭 전환 뒤에도 최근 대화가 이어집니다. 웹 조회는 `GET /api/chat?limit=<1..200>`(기본 100)입니다.

### 스크린세이버 (코드레인)

- TUI에서 60초 동안 입력이 없거나 Services 화면에서 `Space`/`m`을 누르면 전체 화면 코드레인 스크린세이버가 열립니다. 웹에서는 주소에 `?view=screensaver`를 붙여 봅니다.
- 스크린세이버에는 **코드레인만** 나옵니다. 뉴럴 오브는 Nexus 화면에만 있고, 스크린세이버에는 오브 표시와 오브 끄고 켜기 키가 없습니다.
- 조작: `r`(두벌식 `ㄱ`) 코드레인 켜기/끄기, `←`/`→` 화면 전환, 그 밖의 키(`Esc`·`Space`·`Enter` 포함)는 복귀입니다. 하단 힌트는 `[r]레인 [Esc]복귀`입니다.

### Reason (Reason Network 연결 상태)

- TUI와 웹이 같은 `tui_pages.page_items("reason", status)` 목록을 씁니다. `tools/silent-hub/core_reason.py`가 로컬 `reason`/`reason-network` 실행 파일을 찾아 구조화 JSON을 내는 `reason network who --json`을 먼저 `shell=False`·5초 타임아웃으로 실행하고, 없거나 실패하면 로컬 MCP `list_team`으로 폴백합니다. 응답은 짧게 캐시하며 원격 OAuth와 1회용 회전형 `refresh_token`은 절대 호출하지 않습니다.
- 이름·장비(`machine`)·에이전트(`agent`)·상태·`unreachable`·`push`/`turn`/`pull`(tier)을 열에 맞춰 정렬해 보여 줍니다(76칼럼 이상에서 장비·에이전트를 별도 열로 표시, 좁은 창은 이름·상태·`unreachable`·tier). 확인된 필드만 그대로 표시하고, 없는 값은 `-`입니다(`유휴`/`작업중` 같은 전용 필드는 가정하지 않습니다).
- 비밀값(토큰·API 키·비밀번호·인증 헤더·쿠키·자격 증명)을 `***`로 가린 원본 필드를 항목의 `raw`, 최상위 응답 필드를 결과의 `meta`에 보존하며, 없는 필드는 값을 지어내지 않고 비워 둡니다.
- 조작: `w`/`s`·`↑`/`↓`·`j`/`k` 선택, `Enter` 선택 항목 상세(대표 필드와 비밀값을 제외한 원본 메타데이터 모두 표시), `r` 새로고침, `Esc`/`q` 복귀. CLI가 없으면 크래시 없이 설치 안내를 보여 줍니다.

### Phones (안드로이드 폰 연결)

- TUI와 웹이 같은 `tui_pages.page_items()` 목록을 씁니다. `tools/silent-hub/core_scrcpy.py`가 `scrcpy/connect-scrcpy.ps1 -ListOnly`(Windows) 또는 `scrcpy/connect-scrcpy.sh --list`(macOS·Linux)를 `shell=False`와 검증된 시리얼 토큰으로만 실행해 발견된 폰을 보여 줍니다.
- 조작: `w`/`s`·`↑`/`↓`·`j`/`k` 선택, `Space` 다중 선택 표시(`[x]`/`[ ]`), `Enter` 선택한 폰 연결(선택이 없으면 커서의 폰 하나), `a` 발견된 모든 폰 연결, `p` 무선 디버깅 페어링(`host:port 코드` 입력 후 `Enter`, `adb pair` 실행), `r` 목록 새로고침, `Esc`/`q` 복귀. 페어링 코드는 로그·파일에 남기지 않고 오류 메시지는 상태줄에 그대로 보여 줍니다. 웹은 같은 키를 `POST /api/page/action`으로 넘겨 공용 페이지 모델이 대상을 정합니다.
- 폰이 없거나 `adb`가 설치되어 있지 않으면 안내 문구를 보여 주고, 실행 중에는 상태줄에 연결 결과를 표시합니다. 실제 폰 화면(scrcpy 창) 열기는 이 PC에 `adb`·`scrcpy`가 설치된 환경에서만 동작합니다.
- 연결된 폰은 배터리 %, Android API 버전, Tailscale IP(`ip -4 addr show`에서 100.64.0.0/10 주소, secret-ok: CGNAT 범위)를 함께 보여 주고(읽지 못하거나 미연결이면 `-`), 목록에는 `[USB]`·`[무선]` 연결 방식이 붙습니다. 이 값은 짧게 캐시해 화면을 막지 않습니다.

### Services (서비스 목록·제어)

- 구 `Monitor` 탭을 흡수한 하나의 서비스 화면입니다. **상단 1줄 요약**에는 장비명·`UP x/y`·`WARN n`·`DOWN n`·CPU/RAM·`SSH: 상태 (나이)`·IME·업데이트 배지(`^ UPDATE`/`* UP TO DATE`)·필터 표시가 나오고, **본문**에는 상태 배지(`* OK`/`! WARN`/`~ PROC`/`- OFF`/`x DOWN`)·이름·상태/포트/작업/PID가 열에 맞춰 정렬됩니다. 요약 집계는 필터 전 전체 목록 기준입니다.
- 조작: `w`/`s`·`↑`/`↓`·`j`/`k` 선택, `Enter` 켜기/끄기 토글, `r` 새로고침, `/` 필터(이름·포트), `l` 로그 꼬리 5줄(저장소 `tmp/logs/*.log`의 최신 5줄), `u` 업데이트 확인, `d` `Storage` 탭 이동, `Space`/`m` 스크린세이버, `Esc`/`q` 종료입니다. `Esc`/`q`로 다른 탭에서 돌아오면 Services로 옵니다.
- **실시간 갱신**: 지금 보고 있는 탭만 자동 갱신합니다. Services 2초 · Agents 2.5초 · SSH/Tasks/Reason/Phones 5초 · Nexus 3초 주기이고 Storage·M11·Macros·Settings는 자동 상태 조회를 하지 않습니다. SSH 상태 파일과 로그는 파일이 바뀌면 바로 반영되고, Reason·Phones는 캐시를 먼저 보여 주면서 뒤에서 갱신하며, 바뀐 화면만 다시 그립니다. 웹은 보고 있는 탭이 없으면 상태 조회를 멈춥니다.
- 응답 없는 포트는 `! WARN`으로 표시하고, 켜려고 하면 시작, 끄면 중지합니다. `dependsOn` 상위가 꺼져 있으면 `! WARN`과 `· 상위 꺼짐 (<상위명>)`이 함께 붙습니다.
- `SILENT` 배너는 로딩 중에만 화면 중앙에 스피너(`⠋⠙⠹…`)·`LOADING`과 함께 보이고, 로드가 끝나면 바로 사라집니다. `LOADING` 글자는 프레임마다 사인파로 밝기가 0.35→1.0으로 부드럽게 오르내립니다(제한 팔레트 EGA는 팔레트 안의 어두운/밝은 단계 전환). `Reason`·`Phones`처럼 외부 조회·탐색이 걸리는 탭에서 처음 불러오거나 새로고침·폰 연결을 실행하는 동안에도 같은 첫 실행 로딩 화면을 그대로 재사용하고, 캐시된 목록이 있으면 먼저 보여 줍니다.
- 목록 맨 아래에는 `Windows Sandbox`(샌드박스) 실행 항목이 함께 나옵니다. 상태는 실행 중(`Running`)·꺼짐(`Off`)으로 보여 주고, 선택한 뒤 `Enter`를 누르면 로그인 자동 실행과 같은 예약 작업 `Sandbox`로 샌드박스(`tmp\sandbox\sandbox.wsb`)를 엽니다. 예약 작업 시작이 권한 거부 등으로 실패하면 같은 런처 `tmp\sandbox\open-sandbox.ps1`을 숨김 창으로 직접 실행해 열고, 둘 다 실패하면 오류를 상태줄에 보여 줍니다. 이미 실행 중이면 창을 건드리지 않고 이미 실행 중이라고만 알려 줍니다. 종료는 안쪽 작업이 사라지므로 TUI에서 하지 않고 샌드박스 창에서 직접 닫습니다. 샌드박스는 상시 감독 서비스가 아니라서 트레이 메뉴에는 나오지 않습니다.
- 웹 `Services` 탭은 TUI와 같은 `tui_pages.render_page_frame` 프레임을 보여 주고 `Enter`로 서비스를 켜고 끕니다(`/api/start`·`/api/stop`). `l` 로그 꼬리, `d` `Storage` 탭 이동, 인증 전에는 켜기/끄기·업데이트가 잠기며 `Settings` 탭 로그인 안내와 업데이트 확인 박스(`/api/update-check`·`/api/update`)를 보여 줍니다. 첫 데이터가 오기 전에는 중앙 `SILENT` 배너 로딩 화면을 보여 줍니다.
- SSH·예약 작업·에이전트 프로세스는 각각 `SSH`·`Tasks`·`Agents` 탭에서 같은 `tui_pages` 목록 모델로 보여 줍니다. 예약 작업은 다음 실행 시각·마지막 결과(성공 `0x0`, 실패는 `! 결과` 경고)·실행 계정을, 에이전트 프로세스는 세션(`S0`/`S1+`)·실행 계정·가동 시간/CPU·리스닝 포트·고아 경고(`! 고아`)를 함께 보여 주고, 허브 상태 조회에 딸려 들어온 `powershell` 같은 잡음 줄은 숨깁니다.
- 구 `tui_monitor.render_frame`(장식 없는 3단 미니멀 모니터, 폭 54칸 미만 2줄 카드, 높이 18줄 미만 1줄 압축)은 `tui.py --once`와 기존 호출 호환용으로 남아 있습니다.

### M11 (파일 탐색·안전 쓰기·CLI 에이전트 연동)

- TUI `M11` 탭은 웹과 같은 `tui_page.m11_listing()` 목록을 터미널의 **단일 창 다중 열 그리드**로 직접 그립니다(좌/우 듀얼 패널이 아닙니다). 열 수는 화면 폭이 허용하는 최대와 항목 수에 맞는 필요한 열 수 중 작은 값(1에서 6열)이고, 한 열은 15행을 넘지 않게 항목을 균등하게 나눕니다. 그래서 창을 최대화해 세로가 길어져도 1열로 줄지 않고, 가로 폭이 넓어지면 2~6열로 늘어납니다. 5~6열에서는 크기 열을 생략합니다. 목록은 열 우선(위→아래, 다음 열)으로 채우고 화면을 넘으면 우측 스크롤바로 페이지를 넘깁니다. 목록 맨 끝에는 `[-A-] [-B-] …` 드라이브 버튼이 붙어 선택막대를 올리고 `Enter`로 그 루트로 전환합니다(`[`/`]`는 드라이브 버튼 사이 이동). 셸 포커스 하단바는 `[←/→] 탭`·`[Enter] 조작 진입` 허브 안내, Inner 포커스 하단바는 `[F1] 도움말`·`[F10] MCD`·`[F11] QCD`·`[F12] 메뉴`·`[Alt+X] 나가기`·`[Esc] 허브로`이고 전체 단축키 표는 `F1` 도움말에 있습니다.
- TUI `M11` 조작: **Shell 포커스**에서는 `←`/`→`·`Tab`/`Shift+Tab`·숫자 `1`~`9`가 다른 탭과 똑같이 탭을 바꾸고 `Esc`/`q`는 Services로 돌아갑니다. `Enter`로 **Inner 포커스**에 들어가면 그때만 `↑`/`↓`·`j`/`k` 행 이동, `←`/`→` 한 열 이동, `Home`/`End`/`PageUp`/`PageDown`, `Enter`/`l` 폴더·드라이브 열기, `Backspace`/`h` 상위, `Space` 선택, `t` 정렬 순환, `o` 정렬 방향(오름/내림), `x` 숨김 파일, `r` 새로고침, `b` 외부 터미널 `m11` 실행(있으면: `tools/m11-opentui`의 `bun run start` 또는 `tools/m11` Go 바이너리/스크립트), `Esc`로 Shell 복귀(모달·오버레이가 열려 있으면 먼저 닫음), `Alt+X`로 M11 탭 나가기(`q`·영문자는 빠른 찾기 문자)입니다. `Alt+C`/`Alt+M`/`Alt+K`/`Alt+R`/`Alt+D`/`Alt+V`는 기존 파일 작업 키(`c`/`m`/`K`/`R`/`d`/`v`)의 별칭입니다.
- TUI 키 입력 디코더(Windows `ReadConsoleInputW` 수정키 비트·POSIX ESC 시퀀스)는 `Alt+문자`(`alt+<c>`), `F1`/`F4`/`F9`~`F12`, `Shift+←`/`→`, `Tab`/`Shift+Tab`(`shift+tab`), `Ctrl+I`(Windows)·`Ctrl+Z`(M11 탭에 있는 동안만 POSIX `ISIG`를 꺼 키로 수신)를 키 토큰으로 돌려줍니다. M11의 파일 찾기는 `Ctrl+I`(Windows)와 `Alt+I`만 쓰고 Shell 포커스에서 `Tab`은 상위 탭 전환입니다(POSIX에서 `Ctrl+I`는 `Tab`(0x09)과 같은 바이트라 찾기는 `Alt+I`를 씁니다).
- M11 1단계(읽기 전용 확장, TUI·웹 공통): 영문자 빠른 찾기(`/` 입력 모드, `Ctrl-L`/`n` 다음 결과, 이름 부분일치·대소문자 무시), `a`/`Alt-U`(TUI `a`) 전체 선택·해제와 `*` 선택 반전(`..` 상위 항목 제외), `o`/버튼으로 정렬 오름/내림 전환(상태줄 `Sort:Name ↑`/`↓`), `[`/`]`로 드라이브·루트 순환(Windows 드라이브 문자, POSIX `/`·홈·저장소 루트), `v`/`F3` 파일 미리보기(최대 64KB·200줄, UTF-8 치환 디코드, 바이너리는 415로 거부).
- M11 2단계(안전한 파일 쓰기, TUI·웹 공통): 복사 `c`/`F5`, 이동 `m`/`F6`, 이름 변경 `R`/`F2`, 폴더 만들기 `K`/`F7`, 삭제 `d`/`F8`입니다. 복사·이동·폴더·이름은 대상 경로 입력 모달(기본값은 현재 패널 경로, `Enter` 실행·`Esc` 취소), 이름 변경은 현재 이름을 미리 채운 입력 모달입니다. 삭제는 `y` 확인을 한 번 더 받은 뒤에만 실행하고(단일 키 삭제 불가), 대상에 폴더가 있으면 내용까지 삭제한다고 안내합니다. 선택(`Space`)이 있으면 선택 항목 전체, 없으면 커서 항목이 대상입니다.
- 2단계 안전 경계: 모든 작업은 1단계와 같은 허용 루트 경계(`..` 400, 루트 밖 절대 경로·심볼릭 링크 이탈 403, 없음 404)를 그대로 쓰고, **루트 디렉터리 자체는 복사·이동·삭제할 수 없습니다**. 덮어쓰기는 하지 않고 대상이 이미 있으면 409로 알립니다. 디렉터리를 자기 자신 안으로 복사·이동하면 400, 비어 있지 않은 폴더는 `recursive` 없이 삭제하면 409입니다. 권한 거부·없는 경로·충돌은 TUI·서버를 멈추지 않고 상태줄/응답 메시지로 보여 줍니다.
- M11 3단계(CLI 에이전트 연동, TUI·웹 공통): 새 셸 실행기를 만들지 않고 기존 **`agent-bridge`**(OpenAI 호환 `/v1/chat/completions`, 별칭별 `shell=False` argv 어댑터)만 유일한 실행 경로로 재사용합니다. TUI에서 `e`(한글 자모 `ㄷ` 포함)를 누르면 프롬프트 모달이 열려 선택(없으면 커서) 항목을 루트 상대 경로로 첨부하고, `Tab`으로 활성 별칭을 고르고 `Enter`로 보냅니다(비차단 실행, 상태줄 `에이전트 실행 중: <별칭>…`). 웹은 `e`/`E`/`F9` 또는 `에이전트` 버튼으로 `#m11AgentOp` 모달을 열고 `보내기`/`Enter`로 보냅니다. 답변은 줄번호·스크롤·잘림 표시가 있는 오버레이(`#m11Agent`/TUI `agent_out`)에서 보고, `g`로 마지막 결과를 다시 열 수 있습니다. 에이전트는 agent-bridge/CLI 설정 권한으로 저장소를 읽거나 고칠 수 있습니다(hub는 명령 문자열을 받지 않습니다). 경로는 `..` 400 / 루트 이탈·심볼릭 링크 탈출 403 / 없음 404 / 루트 자체·NUL·제어문자·백틱 400으로 검증해 정규화한 루트 상대 POSIX 경로만 코드 펜스 안에 줄당 하나로 넣습니다. 별칭은 활성 목록과 일치해야 하고, 선택한 루트가 해당 별칭과 실행 가능한 직접 `fallback_models` route들의 `working_directory`와 다르면 400으로 거부합니다. 상한은 `paths` 20개(초과 413), `prompt` 2000자(초과 413), 최종 메시지 8KB(초과 413), 요청 타임아웃 120초(504), 표시 답변 32KB·200줄(잘림 시 `truncated:true`), 서버 프로세스 전역 실행 락 1건(점유 중 409)이며 agent-bridge 429는 429로 전달합니다(브리지 불가 503, 잘못된/미등록 별칭 400, 기타 브리지 실패 502). 응답에는 클램프한 답변(`reply`)만 싣고, 로그에는 프롬프트·답변 본문과 브리지 토큰을 남기지 않습니다.
- 웹 `M11` 탭은 Mdir III 감성의 듀얼 패널(좌/우) 파일 탐색기입니다. 표시 형식은 `tools/m11-opentui/src/theme.ts`·`config.ts`·`fs.ts`를 그대로 따릅니다: 확장자색(`exe/com` `#55FF55`, `bat/cmd` `#FFFF55`, `doc/txt/md/hlp` `#00AAAA`, 기본 `#AAAAAA`, 디렉터리 `#AA5500`).
- M11의 크롬·패널 바탕·테두리·머리글·상태줄·단축키줄은 현재 활성 테마(`crt-green`/`ega`/`codec`, `core.THEMES`)를 따릅니다(TUI·웹 공통). 파일명 확장자색만은 오리지널 Mdir III 색을 그대로 유지합니다.
- 표시: 상단 경로 바(`Path <경로>/*.*`, 오른쪽 `Volume [ROOT]`/`Volume [C_DRIVE]`), 패널 제목·머리글(`Name`/`Ext`/`Size`/`Modified`), 행(`mark`+이름+확장자+크기+수정일 `YY-MM-DD HH:mm`, 디렉터리 `[ SubDir ]`, 상위 `..` `[ Up-Dir ]`), 상태줄(`N File  N Dir  N Byte  N Free  Sel:N  Sort:Name ↑  Root:<라벨>`), 하단 키 안내줄.
- 조작: `Tab` 패널 전환, `↑`/`↓`·`j`/`k` 이동, `PageUp`/`PageDown`·`Home`/`End`, `Enter` 또는 클릭으로 폴더 진입(파일은 안내만), `Backspace` 상위 이동, `Space` 선택, `*` 선택 반전, `U`/`a` 전체 선택, `o` 정렬 방향, `[`/`]` 루트 전환, `v`/`F3` 파일 미리보기, `H` 숨김 파일 표시, `Esc` 선택·찾기 해제. 마우스로 행을 클릭해 폴더 진입·`..` 상위 이동도 됩니다. 파일 작업은 복사 `C`/`F5`, 이동 `M`/`F6`, 이름 변경 `R`/`F2`, 폴더 만들기 `K`/`F7`, 삭제 `D`/`F8`(확인 모달의 `삭제` 버튼·`Enter`/`y` 뒤에만 실행)입니다.
- 빠른 찾기: 목록에서 영문자를 치면 검색어가 쌓이며 이름이 부분일치하는 첫 항목으로 이동하고, `/`는 검색 입력 모드(어떤 글자든 검색어로 입력), `Ctrl-L`·`n`은 다음 일치 항목으로 이동합니다. `Esc`는 검색어만 지우고 미리보기가 열려 있으면 먼저 닫습니다.
- 정렬은 `N 이름`·`E 확장자`·`S 크기`·`T 날짜`·`O 없음` 버튼과 `오름/내림` 버튼(API `sort`·`reverse`), 숨김 파일은 `H`/버튼(API `hidden`), 루트는 `[`/`]` 버튼(API `root`)입니다. 디렉터리는 방향과 무관하게 파일보다 먼저 옵니다.
- 읽기 전용 1단계의 `READ-ONLY` 배지와 안내는 2단계에서 `SAFE WRITE` 배지와 작업 모달(`#m11Op`)로 바뀌었고, 3단계에서 `AGENT` 배지와 에이전트 모달(`#m11AgentOp`)·결과 오버레이(`#m11Agent`)가 더해졌습니다. 에이전트 실행은 agent-bridge 하나로만 하며 임의 셸 명령 실행·명령 템플릿 입력 경로는 없습니다. 파일 실행·MCD·QCD·에이전트 슬롯은 여전히 웹에 없고 터미널 `m11` 소관입니다. 드라이브/루트 전환은 허용된 루트 목록(`/api/m11/list`의 `roots`) 사이에서만 순환하고, 루트를 바꾸면 에이전트 결과 오버레이를 닫습니다.
- API(에이전트, 3단계): `GET /api/m11/agents?root=<허용 루트>`는 `read_allowed(query)`로 agent-bridge `/v1/models`의 활성 별칭 목록(`agents:[{alias,id,label}]`·`default`·`limits`)을 돌려주며(모델 id는 `model_id_prefix` 규칙으로 별칭에 접어 중복 별칭은 하나만), 차가운 모델 태그 탐색으로 `/v1/models`가 지연되면 `/health`의 활성 별칭으로 대체합니다. 브리지가 없으면 200 `{ok:true, bridge:false, agents:[], error:"agent bridge unavailable"}`로 화면을 유지합니다. `POST /api/m11/agent`는 본문 `{root?, agent, prompt, paths}`만 받고 쓰기 라우트와 같은 순서로 `Origin`↔`Host` 검사(403) → **`authenticated(query)`**(401, 루프백 `read_allowed`만으로는 통과 불가) → 검증·실행 순으로 처리합니다. 응답은 `{ok, agent, reply, truncated, line_count, bytes, paths, elapsed_ms, root, root_label, roots}`이며 오류는 400/401/403/404/409/413/429/502/503/504입니다. 서버 로그는 `m11 agent via web`으로 별칭·경로 수·소요 시간만 남깁니다.
- API(읽기): `GET /api/m11/list?path=<루트 기준 경로>&sort=...&reverse=0|1&hidden=0|1&root=<허용 루트>`(인증은 모니터 서버와 같음). 경로는 선택한 루트(`REPO_ROOT` 기본) 안으로 엄격히 제한해 `..`는 400, 심볼릭 링크 등으로 경계를 벗어나면 403, 없으면 404를 돌려줍니다. `GET /api/m11/preview?path=<파일>&root=<허용 루트>`는 같은 인증·경계 검사로 최대 64KB·200줄의 읽기 전용 텍스트 미리보기(`lines`·`truncated`)를 돌려주고 바이너리는 415입니다.
- API(쓰기, 2단계): `POST /api/m11/copy`(`src`·`dest`), `POST /api/m11/move`(`src`·`dest`), `POST /api/m11/rename`(`src`·`name`, 정확한 새 이름만 허용 — 기존 이름·폴더면 409), `POST /api/m11/mkdir`(`dest`), `POST /api/m11/delete`(`src`·`confirm:true`·선택 `recursive:true`)입니다. 모두 `Origin`↔`Host` 검사와 **`authenticated(query)`**(다른 변경 라우트와 같은 쓰기 인증 — 토큰·로그인 쿠키·테일넷)를 요구하고, `read_allowed`(루프백 허용)만으로는 쓰지 못합니다. 서버는 쓰기 요청을 한 번에 하나씩 직렬화하고, 파일 복사는 `O_EXCL`로 새 파일만 만들어 덮어쓰기를 막습니다. 경계 검증과 파일 조작 정본은 `tui_m11.py`(`m11_copy`·`m11_move`·`m11_rename`·`m11_mkdir`·`m11_delete`)이고 `web/tui_page.py:m11_write_payload`가 허용 루트 목록을 적용합니다. 삭제는 `confirm: true`가 없으면 400입니다.

### Macros (키보드 매크로 목록·미리보기)

- TUI `Macros` 탭은 `macros.load_macros()`로 검증한 목록(이름·스텝 수·설명·`[secret]` 표시)과 검증 상태를 보여 줍니다. `W`/`S`·`↑`/`↓`·`j`/`k` 선택, `Enter` 선택 매크로 dry-run 미리보기(비밀값 미해석), `r` 다시 읽기, `a` 실제 키 입력은 `y` 확인 뒤에만 실행, `Esc`/`q` 복귀입니다.
- 웹 `Macros` 탭은 같은 목록·검증 상태를 보여 주고 행마다 `미리보기` 버튼으로 dry-run trace(텍스트는 길이만, 비밀값은 `***`)를 표시합니다. 실제 키 입력 버튼은 `tray-config.json`의 `macros.webApply: true`일 때만 그려지고 2단계 confirm 뒤 `X-Silent-Tray-Action: macros-apply` 헤더로 실행합니다(기본은 꺼짐).
- API: `GET /api/macros`(설정 검증 상태·목록 요약, 텍스트 값·비밀값·ref 없음)와 `POST /api/macros/<name>/run`(기본 dry-run, `apply:true`는 `webApply` 설정 + 인증 + 전용 헤더 3중 가드, Origin↔Host 검사). `monitor-server.py --macros-config <경로>`로 설정 파일을 지정합니다.

### Settings (통합 설정)

- TUI `Settings` 탭은 `W`/`S`·`↑`/`↓`·`j`/`k`로 행을 고르고 `Enter`/`Space`로 테마·코드레인 기본값·음성 백엔드·화면 전환키를 바꿉니다(전환키 행에서는 새 키를 한 번 눌러 저장하고 캡처 중에는 `Tab`·화살표도 탭을 바꾸지 않습니다). `r`은 설정값(`tmp/tui-state.json` 우선, 기본값 `tray-config.json`)을 다시 읽고, `Esc`/`q`는 Services로 돌아갑니다.
- 웹 `Settings` 탭은 같은 설정을 편집합니다: **테마**(`crt-green`/`ega`/`codec`, `POST /api/theme` 또는 `POST /api/settings`), **음성 백엔드**(`builtin`/`glassist`, `GET`/`POST /api/voice`), **화면 전환키**(`tui.keybindings.prevView`/`nextView`), **저사양 모드 코드레인 기본값**(`tui.rain`), **인증(로그인/토큰/로그아웃)**.
- 설정 읽기/저장 API는 `GET`/`POST /api/settings`입니다. 읽기는 `read_allowed(query)`(루프백 또는 토큰·쿠키·테일넷 인증), 저장은 `authenticated(query)`를 검증합니다. 저장은 `core.save_tui_settings()`가 값을 검증한 뒤 git이 추적하지 않는 런타임 상태(`tmp/tui-state.json`, 음성 백엔드는 `tmp/voice-backend.json`)에 원자적 UTF-8(`.tmp` → `os.replace`)로 씁니다. 추적 설정 `tray-config.json`은 기본값으로만 읽고 실행 중에는 고치지 않습니다(작업 트리가 더러워지면 트레이·웹훅 자동 pull이 건너뛰어지기 때문입니다). 잘못된 테마·빈 전환키·불리언이 아닌 `rain`은 400이고 파일은 바뀌지 않습니다.
- 구 GUI 모니터 탭의 음성 백엔드와 로그인/토큰 UI는 이 탭으로 그대로 옮겼습니다.

### 오류 표시 정본 (`core_errors.py`)

오류 표시 경로(풍선 알림·`MessageBox`·오류 창 폼·산재한 stderr 로그)를 하나로 합쳤습니다. **포커스를 뺏는 팝업/창은 쓰지 않습니다.**

- **정본 `core_errors.py`**: `record(source, exc)`가 비밀값을 `mask_chat_secrets`로 가린 한 줄 요약을 만들고, `[core] <source> failed: <요약>` stderr 로그와 상태 오류 레코드(`{"source","error"}`)를 같은 값으로 남깁니다. `clear(source)`는 성공으로 해소된 항목을 지우고, `status_errors()`가 TUI 상태 화면이 읽는 단일 목록입니다. 해소되지 않은 항목은 900초 뒤 표시에서 빠지고, 같은 source·같은 요약이 계속 실패하면 로그 줄을 반복하지 않습니다.
- **공유 저장소 `tmp/hub-errors.json`**: Windows 트레이(`hub-errors.ps1`의 `Write-HubError`/`Clear-HubError`)와 브리지 런처(reason·slack)도 같은 형식으로 써서, 다른 프로세스의 오류(작업 재시작 실패, 음성 백엔드 전환 실패, 자동 pull 건너뜀/실패, 브리지 시작 실패, 모듈 실행 실패)가 TUI 상태 화면에 같이 보입니다. `core.py`는 `record_error`·`clear_error`·`error_summary`·`status_errors`로 재수출합니다.
- **TUI 표시**: `build_status()`의 `errors`(상태 필드 + `status_errors()` 합침)를 앱 쉘 상태표시줄의 `! 오류 N (최근 source)`와 Services 탭 맨 위 오류 행(최대 3건 + `L` 로그 안내)이 그대로 읽습니다. TUI 동작 실패(백그라운드 작업·설정·매크로·M11·Storage 스캔·agent-bridge 채팅·상태 폴링)도 `core.record_error(...)`로 같은 정본에 기록합니다.
- **트레이·브리지**: `platform-windows/tray-status.ps1`의 `MessageBox`·`Show-TrayNotice`(풍선)를 없앴고 `Write-TrayError` 하나가 콘솔·`tmp/logs/tray-events.log`·`tmp/hub-errors.json`에 기록합니다. `agent-bridge/reason/run.ps1`·`agent-bridge/slack/run-profile-bridge.ps1`의 `Show-SilentError` 오류 창 호출도 로그 + `Write-HubError`로 바꿨습니다.

### Storage (저장소 용량)

- 숨어 있던 저장소 용량 화면을 독립 `Storage` 탭으로 되살렸습니다. Services에서 `d`, Nexus에서 `/storage`·`/용량`(하위 호환 `/repo`·`/disk`·`/디스크`), 탭 클릭·`←`/`→`로 들어갑니다. TUI·웹·API(`/api/repo-size`·`/api/frame?view=storage`) 모두 `core_repo_size.py`의 같은 스캔 결과를 씁니다.
- TUI 조작: `j`/`k` 이동, `Enter`/`l` 폴더 열기, `h`/`Backspace` 상위 폴더, `g` `.git` 포함, `t` 정렬(용량/이름), `r` 다시 스캔, `Esc`/`q` Services로 복귀입니다.
- 웹 `Storage` 탭은 `#storage` 저장소 브라우저로 폴더를 클릭해 들어가고 `상위`·`.git`·`정렬`·`재스캔` 버튼을 제공합니다. 옛 주소 `?view=repo`·`?view=repo_size`는 Storage로 이어집니다.

## 공통 설정 (`tray-config.json`)

TUI·웹·트레이가 함께 읽는 설정입니다.

| 설정 키 | 값 | 하는 일 |
| --- | --- | --- |
| `tui.keybindings.prevView` | `left` (기본) | 이전 화면으로 가는 키 (`tmp/tui-state.json` keybindings가 우선) |
| `tui.keybindings.nextView` | `right` (기본) | 다음 화면으로 가는 키 (`tmp/tui-state.json` keybindings가 우선) |
| `tui.theme` | `crt-green`(기본) · `ega` · `codec` | 화면 테마 기본값 (`tmp/tui-state.json` theme이 우선) |
| `tui.rain` | `true`(기본) · `false` | 저사양 코드레인 기본값(끄면 TUI·웹이 코드레인 없이 시작, `tmp/tui-state.json` rain이 우선) |
| `chatHeight` (`tmp/tui-state.json`) | 없음/`null`(기본, 자동 높이) · 4 이상 정수 | Nexus 채팅창 높이(줄). 경계선 드래그·`/height`가 저장하고, 작은 창에서는 자동으로 클램프됩니다 |
| `tui.shell.menuBar` | `true`(기본, 4단) · `false`(3단) | 공통 앱 쉘 상단 메뉴바 1행 표시 |
| `tui.shell.tabBar` | `true`(기본) · `false` | 공통 앱 쉘 탭 바 1행 표시 |
| `tui.shell.statusBar` | `true`(기본) · `false` | 공통 앱 쉘 하단 상태표시줄 1행 표시 |
| `voice.backend` | `builtin` · `glassist` | 지금 켜 둘 음성 백엔드 기본값 (`tmp/voice-backend.json` backend가 우선) |

실행 중 바꾸는 값(테마·코드레인 기본값·전환키·채팅창 높이·음성 백엔드)은 git이 추적하지 않는 `tmp/tui-state.json`·`tmp/voice-backend.json`에 저장하고, `tray-config.json`의 같은 키는 기본값으로만 읽습니다. 실행 중 추적 파일을 고치면 작업 트리가 더러워져 트레이 `git pull --ff-only`와 웹훅 `safe_pull.py`의 자동 pull이 `dirty`로 건너뛰어지기 때문입니다.

- **화면 전환키**: `core.load_tui_keybindings()`가 기본값에 설정을 합칩니다. 잘못된 값은 기본값으로 돌아갑니다. `core.VIEW_ORDER` 순서(Nexus → Services → Storage → … → M11 → Macros → Settings)로 돌고, Nexus 채팅 입력란에 포커스가 있을 때는 방향키를 입력에 쓰고, 포커스가 없거나 1줄 바로 접혔을 때만 화면을 바꿉니다. TUI `M11`도 Shell 포커스에서는 다른 탭처럼 `←`/`→`로 탭을 바꾸고, `Enter`로 Inner 포커스에 들어갔을 때만 `←`/`→`가 그리드 열 이동입니다. 구 화면 이름(`monitor`·`main`·`repo`·`repo_size`)은 `core.VIEW_ALIASES` 별칭으로 계속 동작합니다. Storage 탭의 폴더 이동(`Enter`/`l`, `Backspace`/`h`)은 그대로입니다.
- **테마(`tui.theme`)**: 값은 `crt-green`(기본, 기존 초록 CRT)·`ega`(IBM EGA 16색)·`codec`(무전 태그 풍) 세 가지입니다. 색 팔레트의 정본은 `core.THEMES`이고 기본값은 `tray-config.json`의 `tui.theme`, 실행 중 바꾼 값은 `tmp/tui-state.json`의 `theme`입니다(`d4b260ba`에서 반영). 바꾸는 곳은 TUI Nexus의 `/theme`·`/테마`(이름을 붙이면 바로 전환, 생략하면 목록), CLI `python cli.py theme-set <crt-green|ega|codec>`(현재 값은 `python cli.py theme`), 웹 상단 `테마` 선택 상자와 `GET`/`POST /api/theme`, `tray.py`의 `🎨 테마` 메뉴입니다. 모두 `core.get_tui_theme()`/`core.set_tui_theme()`를 씁니다. 웹은 `/api/frame?theme=<이름>`으로 그 프레임만 다른 테마로 받을 수도 있습니다.
- **음성 백엔드**: `builtin`(내장 음성, `wakeword@control-chat-ui`)과 `glassist`(GLaSSIST) 중 하나만 켜집니다. 전환은 `python cli.py voice-switch <builtin|glassist>`(현재 값은 `voice-status`), 웹 `Settings` 탭과 `GET`/`POST /api/voice`, 트레이 메뉴 `🎤 음성 백엔드`에서 합니다. 다른 백엔드는 끄고 고른 쪽만 켭니다. 선택은 `tmp/voice-backend.json`에 저장하고 `tray-config.json`의 `voice.backend`는 기본값으로만 읽습니다.
- **저사양 코드레인 기본값(`tui.rain`)**: `core.get_tui_rain()`이 읽고 TUI `run_tui`의 `ss_show_rain` 초기값과 웹 `SS.rain`이 이것을 씁니다. 바꾸는 곳은 웹 `Settings` 탭(저사양 모드 토글, `POST /api/settings {"rain": false}`)·TUI `Settings` 탭이고 저장은 `tmp/tui-state.json`의 `rain`, TUI·웹 안에서 누르는 `r`/`/rain`/레인 버튼은 그 세션의 토글입니다.
- **앱 쉘(`tui.shell`)**: `core.get_tui_shell_config()`가 `tui.shell`을 기본값(`menuBar: true`, `tabBar: true`, `statusBar: true`)과 병합해 돌려주고 `run_tui`가 `app_shell_layout()`·`render_app_shell()`에 넘깁니다. 없는 키와 불리언이 아닌 값은 기본값을 씁니다.
- **채팅창 높이(`tmp/tui-state.json`의 `chatHeight`)**: `core.get_tui_chat_height()`가 읽고(없거나 4 미만·정수가 아니면 `None`=자동) `core.save_tui_chat_height()`가 검증해 원자적 UTF-8로 저장합니다. 높이는 `tui.clamp_nexus_chat_height()`가 [4줄, 화면 높이 - 6줄]로 클램프해 창을 줄여도 VUI 상단 여유와 채팅 최소 4줄을 지킵니다. 바꾸는 곳은 Nexus 채팅창 경계선 드래그, `/height <N>`·`/높이 <N>`·`/height auto`, 웹 Nexus 경계선 드래그·같은 명령, `POST /api/settings {"chatHeight": N|null}`입니다.
- **UTF-8 BOM 설정 파일**: PowerShell 5.1이 저장한 것처럼 UTF-8 BOM으로 시작하는 `tray-config.json`도 모든 Python 리더(`core.monitor_port`, `monitor-server.py`, `connections.py`, `core_config.py`, `macros.py` 등)가 `encoding="utf-8-sig"`로 파싱합니다.
- **JSON Schema**: `tray-config.schema.json`이 이 파일의 필드·타입 계약(Draft 2020-12)입니다. `tray-config.json`은 `"$schema": "./tray-config.schema.json"`으로 연결하고 `tests/test_tray_config_schema.py`가 실제 설정 파일과 계약을 대조합니다. 새 설정 키를 넣으면 스키마와 테스트를 같은 변경에서 갱신합니다.

## 저사양 모드 (코드레인 켜기/끄기)

코드 레인(녹색 글자 비)은 화면은 예쁘지만 저사양 기기에서는 부담이 됩니다. 코드 레인만 끄고 시계·상태 표시(그리고 Nexus 화면의 오브)는 그대로 둘 수 있습니다.

| 위치 | 방법 |
| --- | --- |
| TUI 코드 레인 화면(스크린세이버·Nexus) | `r` (두벌식 `ㄱ`) |
| Nexus 채팅창(포커스 없음) | `r` (두벌식 `ㄱ`) |
| Nexus 채팅 입력 | `/rain` · `/레인` |
| 웹 | 상단 `레인` 버튼 · `r` 키 · 주소에 `?rain=0`을 붙여 끈 채로 열기 · `Settings` 탭의 코드레인 기본값(`tui.rain`) |

## 터미널 이미지 미리보기 (실험)

터미널에서 그림 파일(PNG·JPEG)을 글자와 색으로 미리 보여 주는 실험 기능입니다. 정본은 `term_image.py` 한 파일이고, 외부 패키지는 꼭 필요하지 않습니다(`Pillow`가 있으면 크기 조절과 하프블록 출력에 씁니다).

| 프로토콜 | 자동 감지 조건 | 출력 | 한계 |
| --- | --- | --- | --- |
| `kitty` | `KITTY_WINDOW_ID`, `GHOSTTY_RESOURCES_DIR`, `TERM`에 `kitty`/`ghostty` | Kitty Graphics Protocol(4096바이트씩 base64 청크) | JPEG는 `Pillow`가 있어야 PNG로 바꿔 보냄 |
| `iterm2` | `ITERM_SESSION_ID`, `TERM_PROGRAM`이 `iTerm.app`·`WezTerm`·`vscode`·`Tabby` | iTerm2 Inline Images(OSC 1337, 칸 단위 `width`/`height`) | iTerm2 계열이 아닌 터미널에서는 안 보임 |
| `sixel` | `WT_SESSION`(Windows Terminal 1.22+), `TERM`에 `sixel`/`foot`/`mlterm` | 하프블록 트루컬러로 폴백 | Sixel 인코더는 아직 없음(감지만 하고 하프블록으로 그림) |
| `halfblock` | 그 밖의 모든 터미널(TTY·비TTY 공통) | `▀` 문자 + 24-bit ANSI 트루컬러 | `Pillow`가 없으면 안내 문구만 출력 |

- 자동 감지는 `kitty` → `iterm2` → `sixel` → `halfblock` 순서로 먼저 맞는 것을 고릅니다.
- 기본 크기는 `60`칸 × `24`행까지이며 `--cols`/`--rows`로 바꿉니다. 그림 비율은 유지하고, 하프블록은 한 칸에 위·아래 2픽셀을 `▀`의 전경색·배경색으로 합성합니다.
- Windows Terminal은 1.22 이상에서 Sixel을 지원하지만, 감지는 `WT_SESSION` 유무만 보므로 구버전에서는 `--protocol halfblock`으로 직접 지정하는 편이 안전합니다.

```bash
python tools/silent-hub/cli.py image-preview assets/preview.png
python tools/silent-hub/cli.py image-preview assets/preview.png --protocol halfblock --cols 40 --rows 12
python tools/silent-hub/cli.py image-preview --detect
python tools/silent-hub/cli.py detect-protocol
python tools/silent-hub/term_image.py assets/preview.png --protocol kitty --cols 40 --rows 12
```

## 공통화 구조

성격이 같은 로직은 한 곳에 두고 TUI·웹·트레이가 함께 씁니다.

| 파일 | 맡은 일 |
| --- | --- |
| `core.py` | 공용 코어 진입점이자 재수출 파사드. 서비스·프로세스·SSH 상태 조회와 제어, 버전·업데이트, 음성 상태(`voice-state`), `agent-bridge` 채팅(`send_agent_chat`), 음성 백엔드 전환, 화면 전환 설정, OS 어댑터(`platform_ops`) 재노출. 실제 구현은 아래 `core_*.py` 모듈에 나뉘어 있고 기존처럼 `core.<이름>`으로 부릅니다 |
| `core_config.py` | 코어 설정·경로·메타: `HERE`, `tray-config.json` 메타(`APP_NAME`·`TASK_NAME`·`PROTECTED_TASKS`), 서비스 목록(`load_config`·`find_service`), 원자적 설정 IO(`_load_raw_config`·`_save_raw_config`) |
| `core_update.py` | git CalVer 버전 조회(`get_version`)와 자동 업데이트(`check_update`·`apply_update`) |
| `core_status.py` | 프로세스·예약 작업·포트·SSH 상태 수집과 캐시된 대시보드 스냅샷(`list_processes`·`build_status`·`overview`·`read_ssh_status`, 캐시용 `_lock`·`_cache`) |
| `core_service.py` | 예약 작업 시작/중지(`start_service`·`stop_service`), 감독형 서비스 정지 표시와 직접 실행·생존 확인(`_stopped_flag`·`_launch_command`·`_start_launch_service`), Windows Sandbox 상태·실행(`sandbox_entry`·`start_sandbox`) |
| `core_scrcpy.py` | scrcpy 폰 연결 공용 코어: `-ListOnly`/`--list` JSON 파싱(`parse_device_list`), 시리얼 토큰 검증(`SERIAL_RE`·`validate_serial`), `shell=False` argv(`build_command`), 목록 캐시(`cached_list`·`refresh_async`), 배터리/API/Tailscale IP 상세 조회(`device_details`·`enrich_devices`·`parse_tailscale_ip`), 비동기 연결(`start_connect`·`connect_status`), 무선 페어링(`start_pair`·`pair_status`·`pair_device`, 코드 비보관·마스킹) |
| `core_reason.py` | Reason Network 상태 공용 코어: 로컬 `reason`/`reason-network` 바이너리 감지(`detect_reason_binary`·`detect_reason_binaries`), 구조화 JSON 우선·텍스트 폴백 파서(`parse_reason_payload`·`parse_reason_who`, `raw` 보존·비밀값 마스킹), `reason network who --json`·로컬 MCP `list_team` 호출(`list_team_cli`·`list_team_mcp`·`list_team`, `shell=False`·5초 타임아웃), 짧은 캐시(`cached_status`·`refresh_async`, TTL 5초). 원격 OAuth·`refresh_token` 미호출 |
| `core_refresh.py` | 탭별 실시간 갱신 주기와 정책 단일 정본(`VIEW_REFRESH_SECONDS`·`refresh_due`·`view_needs_status`·`view_overview_max_age`) |
| `core_voice.py` | 음성 상태(`voice-state`)·진단·캡션 계약(`CAPTION_*`·`write_voice_caption`/`read_voice_caption`/`format_caption_elapsed`, 녹음·MCP 활성/요청 중 빨간 신호등 톤 `CAPTION_RED_STAGES`·`caption_signal`)·MCP 연결/해제 알림 이벤트(`tmp/mcp-session-event.json`·`read_mcp_session_event`/`write_mcp_session_event`)·공용 캡션 윈도우 헬퍼(`spawn_caption_window`·`stop_caption_window`·`caption_overlay_alive`, 하트비트 PID 파일 `tmp/voice-caption.pid` 재사용) ·실측 레벨(`voice-level.json`·`resolve_voice_energy`) 공유 파일 정본 |
| `core_voice_backend.py` | 음성 백엔드(`builtin`/`glassist`) 읽기·배타 전환·복구(`get_voice_status`·`switch_voice_backend`·`ensure_voice_backend`) |
| `core_net.py` | 폰 페어링 주소(`get_pair_urls`)와 `agent-bridge` 채팅 HTTP(`load_agent_bridge_target`·`send_agent_chat`) |
| `health_contract.py` | 상시 HTTP 서비스 `/health` 공통 5필드 기준 계약(`build_health`·`validate_health_payload`, 정본 문서 `config/health-schema.md`) |
| `core_chat.py` | Nexus 채팅 로그 정본: JSONL 영속화(`tmp/nexus-chat.jsonl`), 원자적 기록·상한(200)·비밀값 마스킹(`chat_log_append`·`chat_log_load`·`chat_log_lines`·`mask_chat_secrets`) |
| `core_tui_settings.py` | TUI·웹 공통 설정 정본: 테마 팔레트(`THEMES`·`THEME_NAMES`·`get_tui_theme`/`set_tui_theme`), 화면 전환키(`load_tui_keybindings`), 앱 쉘(`get_tui_shell_config`), 코드레인(`get_tui_rain`), 채팅창 높이(`get_tui_chat_height`·`save_tui_chat_height`), 통합 설정(`get_tui_settings`·`save_tui_settings`) |
| `tui.py` | TUI 진입점. 콘솔 입력·메인 루프·CLI를 맡고, 화면 모듈의 공개 이름을 그대로 재수출합니다. Windows에서는 `ReadConsoleInputW`로 키·마우스 이벤트를 직접 읽습니다 |
| `tui_style.py` | 터미널 크기·폭 계산, ANSI 색·박스 조립, 배너·그라데이션·테마(`SS_*`가 아닌 공용 상수) |
| `tui_keys.py` | 두벌식 한글 자모 ↔ 물리 키 매핑, 화면 전환키 판정, 키 힌트 정본(`CONTROL_KEYS`·`TAB_EXTRA_KEYS`·`format_key_hints`·`focus_badge`) |
| `tui_screensaver.py` | 코드레인 스크린세이버·Nexus VUI(뉴럴 오브 + 코드레인)·스펙트럼 애널라이저 렌더와 `SS_*`·`SPECTRUM_*` 상수 정본 (`render_screensaver_frame`은 오브 없는 코드레인 전용, 오브는 `render_vui_frame`) |
| `tui_voice.py` | Voice HUD(뉴럴 오브·상태 표시·하단 정적 라벨) 렌더 |
| `tui_nexus.py` | Nexus 레이아웃(`nexus_chat_layout`·`nexus_sys_layout` 등)·슬래시 명령·입력 처리·프레임 렌더 |
| `tui_monitor.py` | 구 Monitor 화면 렌더(`tui.py --once`·호환용, 서비스 요약·필터·로그 패널)와 로딩 화면 렌더 |
| `tui_repo.py` | Storage 용량 뷰: `core_repo_size.py` 스캔 결과의 목록·요약·드릴다운 렌더 |
| `tui_m11.py` | M11 탭(단일 창 다중 열 그리드·드라이브 버튼·키 정규화 `normalize_m11_key`)과 2단계 파일 쓰기 정본(`m11_copy`·`m11_move`·`m11_rename`·`m11_mkdir`·`m11_delete`), 3단계 에이전트 실행 정본(`m11_run_agent`·`m11_list_agents`·`m11_agent_message`·`m11_clip_reply`), 외부 m11 실행 |
| `tui_macros.py` | Macros 탭(목록·검증 상태·dry-run 미리보기). 매크로 로드·검증·실행은 `macros.py` 정본을 그대로 씁니다 |
| `tui_shell.py` | 공통 앱 쉘(메뉴 바·탭 바·상태표시줄)·Settings 탭 렌더 |
| `web/tui_page.py`·`web/page.html`·`web/page.css`·`web/page_*.js` | 서버가 그린 프레임을 웹에 표시하고 입력·탭·Storage(`/api/repo-size`) 요청을 전달합니다 |
| `platform_ops.py` | 크로스플랫폼 OS 어댑터(`psutil` 조회 + OS별 예약 작업 제어 + 공통 PowerShell·웹 위젯·트레이 재시작 도우미) |
| `control-chat-ui/window_probe.py` | 창 제목(캡션) 조회·검색 단일 어댑터(`list_windows`·`find_window_by_caption`·`platform_backend`: Windows PowerShell / macOS osascript / Linux wmctrl·xdotool·AT-SPI) |
| `control-chat-ui/caption_posix.py` | POSIX 데스크톱 공용 캡션 오버레이(Windows `caption.ps1`과 같은 `tmp/voice-caption.json` 계약, tkinter) |
| `tray.py` | `pystray` 기반 크로스플랫폼 트레이 런처 |
| `term_image.py` | 터미널 이미지 프로토콜 감지(`detect_protocol`)와 미리보기 렌더(`render_image`) 정본(Kitty·iTerm2·Sixel·하프블록) |

- **음성 상태(`voice-state`)**: `tmp/voice-state.txt`에 `IDLE`/`LISTENING`/`PROCESSING`을 쓰고, TUI·웹이 `core.read_voice_state()`로 읽습니다. 30초 넘게 갱신이 없으면 `IDLE`로 봅니다. 정본은 `core_voice.py`의 `write_voice_state()`/`read_voice_state()` 한 곳이며 `core.py`가 그대로 재수출합니다.
- **코어 모듈 분리**: `core.py`는 진입점·재수출 파사드로 남고 구현은 `core_config.py`·`core_update.py`·`core_status.py`·`core_service.py`·`core_voice.py`·`core_voice_backend.py`·`core_net.py`·`core_chat.py`·`core_tui_settings.py`로 나뉩니다. 하위 모듈은 서로를 호출하거나 기본 경로(`HERE`)를 읽을 때 `core` 파사드를 호출 시점에 거치므로 `core.<이름>`·`core.HERE` 몽키패치가 예전처럼 동작합니다.
- **예약 작업 목록**: Windows의 `예약 작업` 화면에는 `silent_sdk` 저장소가 등록한 작업과 `tray-config.json`에 적힌 작업만 보이고, OneDrive처럼 컴퓨터에 함께 설치된 다른 프로그램의 작업은 보이지 않습니다.
- **agent-bridge 채팅**: TUI Nexus와 웹 Nexus가 같은 `core.send_agent_chat()`을 씁니다. 토큰과 주소는 `core.load_agent_bridge_target()`이 `agent-bridge` 설정에서 찾습니다. M11 3단계의 활성 별칭 목록은 `core.list_agent_models()`가 같은 설정·토큰으로 `/v1/models`를 읽어 `{alias,id,label}`로 정규화합니다.
- **채팅 로그 영속화**: `core_chat.py`의 `chat_log_append()`/`chat_log_load()`/`chat_log_lines()`가 `tmp/nexus-chat.jsonl`에 채팅 줄을 마스킹해 저장하고 최근 항목만 유지합니다. `core.py`가 그대로 재수출하며 TUI(`tui.py`)·웹 서버(`monitor-server.py`·`web/tui_page.py`)·웹 페이지(`GET /api/chat`)가 함께 씁니다.
- **TUI 화면 모듈**: 화면별 렌더링은 `tui_screensaver.py`·`tui_voice.py`·`tui_nexus.py`·`tui_monitor.py`·`tui_repo.py`·`tui_m11.py`·`tui_shell.py`로 나뉘고, 공용 상수·스타일은 `tui_style.py`, 키 규칙은 `tui_keys.py`에 있습니다. `tui.py`는 진입점으로 남아 모든 공개 이름(`render_frame`, `render_nexus_frame`, `SS_*` 등)을 재수출하므로 웹(`web/tui_page.py`)·CLI·테스트는 예전처럼 `tui.<이름>`을 그대로 씁니다.
- **Windows 콘솔 입력**: `tui.py`는 Windows에서 `ReadConsoleInputW`로 키·마우스 이벤트(화살표 `VK 0x25`/`0x27`, 마우스 클릭)를 읽습니다. 파이프 입력이 아닐 때 Nexus 입력이 멈추던 문제를 없앴고, POSIX에서는 기존 `termios`·이스케이프 파싱을 씁니다.

## 크로스플랫폼 실행

### `tray.py` (`pystray` 트레이 런처)

Windows·macOS·Linux에서 도는 트레이 프로그램입니다. 기능은 `core.py` 헬퍼를 직접 불러 씁니다.

- 메뉴: 맨 위 앱 이름·버전, 서비스마다 상태 점(`●` 정상, `◐` 살아 있지만 포트 응답 없음, `○` 꺼짐)과 `시작`/`중지`, `🎤 음성 백엔드`(`내장 음성 (builtin)`/`GLaSSIST (glassist)` 배타 전환), `🎨 테마`(`crt-green`/`ega`/`codec` 라디오, `core.get_tui_theme`/`set_tui_theme` 연결, core에 테마 API가 없으면 비활성 안내), `🌐 Nexus 웹 열기`(`http://127.0.0.1:8777/tui?view=nexus`), `종료`.
- 설치와 실행:

```bash
pip install -r tools/silent-hub/requirements-hub.txt
python tools/silent-hub/tray.py
```

- `pystray`·`Pillow`가 없으면 설치 안내(`pip install -r tools/silent-hub/requirements-hub.txt`)를 출력하고 0이 아닌 코드로 끝납니다. `psutil`은 있으면 쓰고 없으면 OS 명령으로 폴백합니다.

### `platform_ops.py` (OS 어댑터)

`get_platform_adapter(os_name=None)`가 현재 OS에 맞는 어댑터를 돌려줍니다. 인자를 생략하면 `os.name`이 아니라 `sys.platform`까지 보는 `platform_key()`(`windows`·`macos`·`linux`·`unsupported`)를 쓰므로, `os.name`이 `posix`인 macOS도 `MacOSAdapter`로 올바르게 갑니다. 공통 인터페이스는 `name`, `list_scheduled_tasks()`, `start_task(name)`, `stop_task(name)`입니다.

| OS (`platform_key()`) | 어댑터 | 예약 작업 조회 | 시작·중지 |
| --- | --- | --- | --- |
| Windows (`windows`) | `WindowsAdapter` | PowerShell `Get-ScheduledTask` (기존 `core.run_ps` 위임) | `Start-ScheduledTask`/`Stop-ScheduledTask` (Disabled 작업은 잠깐 Enable했다가 원래대로 되돌림) |
| macOS (`macos`) | `MacOSAdapter` | `launchctl list` + `~/Library/LaunchAgents/*.plist` | `launchctl bootstrap/bootout`(`gui/<uid>`), 구형·실패 시 `launchctl load -w`/`unload -w` |
| Linux (`linux`) | `LinuxAdapter` | `systemctl --user list-units/list-timers --output=json`(미지원 시 텍스트 폴백) + `crontab -l` | `systemctl --user start/stop` (crontab 항목은 제어 대상이 아님) |

- 공통 조회 함수: `iter_processes()`(프로세스 목록), `find_listening_ports()`(리스닝 포트), `has_psutil()`(설치 여부). `core.get_platform_adapter()` 등으로 `core`에서도 그대로 부릅니다.
- `psutil`이 있으면 프로세스 목록·리스닝 포트를 `psutil`로 먼저 읽고, 없거나 권한이 없으면 `ps`(macOS·Linux) / PowerShell CIM(Windows), `ss`·`lsof`·`netstat`으로 안전하게 폴백합니다. 명령줄 매칭은 기존 `core.find_matches()`가 맡습니다.
- Windows 전용이던 나머지 실행 도우미도 `platform_ops.py`에 크로스플랫폼 대응을 둡니다.
  - `resolve_powershell()`·`run_powershell()`: Windows는 `powershell.exe`, macOS·Linux는 `pwsh`(PowerShell 7)가 있으면 실행하고, 없으면 `PlatformUnsupportedError`로 설치 안내를 담아 명확히 알립니다. `core.run_ps()`도 POSIX에서는 이 경로를 거칩니다.
  - `terminate_process(pid)`: Windows는 `taskkill`, POSIX는 `SIGTERM`/`SIGKILL`. 예약 작업 서비스 시작·중지(`core_service`)도 비Windows에서는 `get_platform_adapter()`의 `start_task`/`stop_task`로 위임합니다.
  - `open_web_widget(url, title_pattern=...)`: Windows는 기존 `platform-windows/open-web-widget.ps1`에 그대로 위임하고, macOS·Linux는 `window_probe`로 기존 창을 찾아 `osascript`/`wmctrl`/`xdotool`로 포커스하거나, 없으면 Chrome 계열을 `--app=<url> --window-size=390,844`로 띄우고, 브라우저가 없으면 기본 브라우저로 엽니다. `platform-windows/launch_widget.py`도 POSIX에서는 이 도우미로 폴백합니다.
  - `restart_tray()`: Windows는 `restart-hub.ps1`에 맡기고(공식 종료 플래그 → 이전 인스턴스가 완전히 끝날 때까지 대기 → 예약 작업 재시작 → 모니터 응답 확인, 최대 120초), POSIX는 실행 중인 `tray.py`를 종료한 뒤 새로 띄웁니다. 찾지 못하면 재시작하지 않고 안내 문구를 돌려줍니다.
  - 비Windows 프로세스 조회(`core_status.list_processes`)는 Linux `/proc`가 없으면 `ps` 기반 `iter_processes()`로 폴백하고, 예약 작업 상태는 launchd/systemd 어댑터에서 읽습니다.

### 창 캡션·UI 탐지 어댑터 (`control-chat-ui/window_probe.py`)

`control-chat-ui`·`remote-mcp`가 창 제목(캡션)으로 대상을 찾을 때 쓰는 단일 어댑터입니다. 공개 API는 `list_windows()`, `find_window_by_caption(pattern)`, `platform_backend()` 세 가지입니다.

| OS | 백엔드 | 동작 |
| --- | --- | --- |
| Windows | PowerShell/Win32 | 기존 `Get-Process` `MainWindowTitle` 조회 경로 그대로(동작 변경 없음). `control_chat_ui.ps1` UIA 워커도 그대로 Windows 전용 경로로 남습니다 |
| macOS | `osascript` | System Events로 앱별 창 제목을 읽습니다. 손쉬운 사용(Accessibility) 권한이 없으면 빈 목록으로 폴백합니다 |
| Linux | `wmctrl -lp` → `xdotool search` → AT-SPI(`pyatspi`) | 도구가 없거나 헤드리스 세션이면 빈 목록으로 폴백합니다 |

모든 외부 실행은 `shell=False` argv와 타임아웃을 쓰며, 도구·권한이 없어도 예외를 내지 않습니다. `control-chat-ui/server.py`는 비Windows에서 `status`를 이 캡션 탐색으로 응답하고, 나머지 UIA 동작(`inspect`·`read`·`send`·`voice`)은 "only available on Windows" 안내와 `platform_unsupported` 오류 코드를 돌려줍니다.

### 공용 캡션 오버레이 (`control-chat-ui/caption_posix.py`)

Windows의 `caption.ps1`과 같은 `tmp/voice-caption.json` 계약(`label`·`tone`·`expires_at`)을 읽는 POSIX 데스크톱 오버레이입니다. `core.spawn_caption_window()`가 Windows에서는 `caption.ps1`을, POSIX에서는 `caption_posix.py`가 있을 때 tkinter 창을 띄웁니다. 두 오버레이 모두 한 프로세스가 상태 파일을 150ms 간격으로 감시하며 문구·점 색을 갱신하고 만료되면 숨으며(부모 PID가 끝나면 종료), PID 파일 `tmp/voice-caption.pid` mtime을 1초마다 하트비트로 갱신합니다. `spawn_caption_window()`는 이 하트비트가 신선한 오버레이를 새로 띄우지 않고 재사용하므로 캡션마다 PowerShell/tkinter를 다시 시작하지 않습니다. tkinter가 없거나 디스플레이에 닿지 못하면 조용히 종료하고 TUI Nexus 캡션은 그대로 동작합니다.

### 검증 상태

- Windows 오버레이 경로(`caption.ps1`·`control_chat_ui.ps1`)는 클릭 통과·포커스 없음·UTF-8 BOM+CRLF 계약을 유지하면서, `caption.ps1`만 상태 파일 감시·프로세스 재사용·하트비트·`-ParentPid`를 더해 갱신했고 `restart-hub.ps1`은 재시작 경합(IgnoreNew·싱글톤 락)을 막도록 이전 인스턴스 종료를 기다렸다가 시작하는 방식으로 보강했으며, `open-web-widget.ps1`은 기본 크기를 390×844로 바꾸고 1번 메인모니터 `WorkingArea` 정중앙(`--window-position`)에 열도록 갱신했고 회귀 테스트를 같은 기준으로 갱신해 통과합니다.
- macOS·Linux 백엔드는 모의 `subprocess` 출력으로 파싱·폴백을 단위 검증했지만, 실제 macOS/Linux GUI(데스크톱 세션·Accessibility 권한·WM)에서의 실행은 이 환경에 해당 GUI가 없어 **실기 미검증**입니다.

### Windows 전용으로 남은 것

`platform-windows/tray-status.ps1`(Windows 작업 표시줄 네이티브 트레이)은 `tray.py`의 Windows 실기 전환이 확인될 때까지 그대로 둡니다. WinForms 메뉴, Job Object(`KILL_ON_JOB_CLOSE` + `BREAKAWAY_OK`), WMI 이벤트 감시, `tray-config.json` 목록 감시는 이 파일에만 있습니다.

그 밖에 Windows API가 본질적으로 필요한 기능은 명확한 오류/미지원 안내로만 남깁니다: `control-chat-ui` UIA 워커의 읽기·전송·음성 버튼 조작, `macros.py`의 `SendInput` 실제 키 입력과 DPAPI 비밀값 복호화, `monitor-server.py`의 Windows 계정 인증(`LogonUserW`)과 미디어 키, Windows Sandbox.

## 아이폰 모니터 페이지

같은 와이파이에 있는 아이폰에서 지켜보는 프로그램 목록과 장비별 SSH 상태를 볼 수 있습니다. SSH 상태는 Muse VM이 1분마다 각 장비에 접속해 확인한 결과이며, 갱신이 3분 넘게 멈추면 끊긴 것으로 표시합니다. 주소는 `http://silent-desktop.local:8777/`입니다. 이 컴퓨터에서 바로 보려면 아이콘을 오른쪽 클릭해 `Monitor page (this PC)`를 누릅니다.

목록과 상태는 인증 없이 보입니다. 켜기/끄기 버튼과 원격 **업데이트 확인 / 업데이트 적용** 버튼은 인증한 뒤에만 활성화됩니다. 인증 방법은 세 가지입니다.
- 폰 페어링 주소 출력: `python "$HOME\silent_sdk\tools\silent-hub\cli.py" pair` (`[tailscale]`/`[lan]` 주소 자동 출력).
- 원격 업데이트 API: `GET /api/update-check` (버전 비교) · `POST /api/update` (`git pull --ff-only` 후 `conhost.exe --headless`로 트레이·모니터 재시작).

- 토큰 주소: 아이콘을 오른쪽 클릭해 `Copy iPhone monitor URL`을 누르면 열쇠(토큰)가 들어 있는 주소가 복사됩니다. 그 주소로 한 번 열면 그 기기는 기억됩니다. 토큰 주소는 다른 사람에게 보내지 마세요.
- 아이디/비밀번호: 페이지 위 로그인 칸에 입력합니다. 계정은 아래 명령으로 처음 만듭니다. 비밀번호는 해시로만 저장되고 기본 계정은 없습니다.
- 알려진 기기: 토큰 주소나 아이디/비밀번호로 한 번 인증하면 쿠키로 기억되어 다음부터는 바로 켜기/끄기가 됩니다.

```powershell
python "$HOME\silent_sdk\tools\silent-hub\monitor-server.py" --set-user <아이디>
python "$HOME\silent_sdk\tools\silent-hub\monitor-server.py" --remove-user <아이디>
```

끄면 프로그램이 바로 종료되고, 켜면 다시 시작됩니다. 로그인할 때 자동으로 켜지는 설정은 바뀌지 않습니다.

## 넥서스 리소스 패널(SYS)

넥서스 화면에는 컴퓨터의 CPU·메모리(RAM)·디스크 사용률과 켜진 지 얼마나 됐는지(UP)를 보여 주는 작은 창이 채팅창처럼 함께 나옵니다. 넓은 화면에서는 VUI 오른쪽 위에 상자로, 좁은 화면에서는 채팅창 바로 위에 한 줄 막대로 나옵니다.

- 표시: `CPU 42%`, `RAM 71% (11.4/16.0G)`, `DISK 38% (190/500G)`, `UP 3d 04h`. 화면 폭이 충분하면 사용률이 막대(게이지)로도 보이고, 자리가 좁으면 막대와 상세 용량을 차례로 줄여 보여 줍니다. 사용률이 높으면(75% 이상 주황, 90% 이상 빨강) 색이 바뀝니다.
- 접기/펼치기: 상자 오른쪽 위의 `[_]`를 누르면 제목줄 한 줄로 접히고(`[□]`), 다시 누르면 펼쳐집니다. 넥서스 채팅 입력란에 `/sys` 또는 `/리소스`를 입력해도 접고 펼 수 있습니다.
- 웹 넥서스(`/tui?view=nexus`)에도 같은 패널이 똑같이 보입니다. 값은 `GET /api/resources`로도 받을 수 있습니다(인증은 모니터 페이지와 같은 방식).
- 값은 2초에 한 번 새로 읽습니다. Windows·macOS·Linux에서 같이 동작하며, `psutil`이 설치돼 있으면 그것을 쓰고 없으면 운영체제가 제공하는 정보(리눅스 `/proc`, 모든 OS 공용 디스크 사용량 조회, 가능한 경우 평균 부하)로 대신 읽습니다. 읽지 못한 항목은 `--`로 표시되고, 조회가 실패해도 화면은 멈추지 않습니다.

## 넥서스 스펙트럼 애널라이저·음성 반응 오브

넥서스 화면의 음성 반응 오브는 말소리 크기(에너지)에 따라 부드럽게 밝아지고 커집니다. 오브 아래·채팅창 위 중앙에는 스펙트럼 애널라이저가 `▁▂▃▄▅▆▇█` 막대그래프로 나오며, 기본값은 현재 테마 팔레트 추종입니다(옵션으로 레인보우 그라데이션 가능).

- 실측 레벨: 음성 인식 쪽(`wakeword.py`)이 마이크 프레임을 읽을 때마다(호출어 대기·STT 녹음 중) `core.write_voice_level(level, bands)`로 `tmp/voice-level.json`에 `0.0~1.0` 값을 원자적 UTF-8 JSON(`ts`, `level`, `bands`)으로 씁니다. TUI·웹 넥서스는 `core.read_voice_level()`로 2초 이내의 신선한 값만 읽고, 파일이 없거나 오래됐거나 파손됐으면 `None`으로 봅니다.
- 실측(`source="live"`)이 있으면 그 레벨·대역을 그대로 쓰고(실측이 0.0이면 0.0 그대로), 없으면 화면 상태에 따른 결정론적 파형(`source="simulated"`)을 씁니다. `IDLE`(마이크 꺼짐·무음)은 레벨 0.0·대역 모두 0.0이라 스펙트럼이 아예 표시되지 않고, `LISTENING`·`PROCESSING`·`SPEAKING`은 활발한 파형입니다.
- `core.resolve_voice_energy(state, frame, num_bars=16)`가 막대 수에 맞춘 `(level, bands, source)`를 돌려주고, 콘솔 `run_tui()`와 웹 `/api/frame`(`web/tui_page.py`)이 같은 결과를 `render_nexus_frame(..., voice_level=..., voice_bands=...)`에 넘겨 터미널과 웹이 1:1로 같게 표시합니다.
- 막대는 `tui.render_spectrum_bars()`가 폭·높이에 맞춰 막대 수를 줄이고 `▁▂▃▄▅▆▇█` 높이로 그리며, 막대 묶음은 할당 영역(화면) 기준 좌우 가운데 정렬입니다. 모든 대역이 0 이하(완전 무음)이면 낮은 막대(`▁`)조차 그리지 않고 빈 출력을 돌려줘 아무것도 표시되지 않습니다. 화면이 좁거나 낮으면 1줄로 줄어들거나 생략되고, SYS 패널·채팅창과는 겹치지 않습니다.
- 색은 기본적으로 현재 테마 팔레트(`orb_shades`)를 따릅니다(`crt-green`·`codec`·`ega` 모두 `spectrumRainbow: False`). `render_spectrum_bars(..., rainbow=True)`를 명시할 때만 레인보우 그라데이션을 켜고, EGA처럼 정해진 16색만 쓰는 테마는 항상 테마 팔레트 색으로 그립니다. 오브는 `voice_level`이 없거나 0.0(무음/IDLE)이면 원래 밝기·크기(1.0)를 유지하고, 실제 음성 에너지가 들어올 때만 밝기 1.0→1.25·크기 1.0→1.16으로 반응합니다.

## 저장소 용량 보기

TUI·웹 `Storage` 탭(또는 Nexus 채팅에서 `/storage`·`/용량`·`/repo`·`/disk`·`/디스크`)에서 저장소 폴더별 용량이 큰 순서로 나옵니다. `.git`(변경 이력) 용량은 폴더 용량과 따로 표시됩니다. 화면 설명은 위 [화면 구성](#화면-구성-tui웹-공통)에 있습니다. 윈도우 트레이의 구 `Repository size` 서브메뉴는 없앴습니다.

명령으로 직접 볼 수도 있습니다(깊이는 `--depth N|all`, 생략 시 무제한).

```powershell
python "$HOME\silent_sdk\tools\silent-hub\core_repo_size.py" --depth 3
python "$HOME\silent_sdk\tools\silent-hub\core_repo_size.py" assets
```

## 유튜브 자동재생·일시정지

아이콘을 오른쪽 클릭해 `▶ YouTube 재생`을 누르면, 이미 열린 유튜브 창·탭이 있으면 미디어 세션으로 재생하고(화면을 뺏지 않습니다), 없을 때만 설정된 재생목록 주소를 세로 위젯 창(Chrome 앱 창)으로 새로 엽니다. `🪟 YouTube 위젯 창`과 `▶ YouTube 재생`은 같은 공용 위젯 실행기로 같은 싱글톤 창을 열어 창이 겹치지 않습니다. `⏸ YouTube 일시정지`는 화면을 건드리지 않고 재생을 일시정지합니다. 재생 주소는 `tray-config.json`의 `youtube.url`에서 바꿀 수 있습니다.

`tray-config.json`의 `youtube.adSkip.enabled`가 켜져 있으면 트레이와 함께 광고 스킵 감시가 자동으로 시작되어, 광고의 건너뛰기 버튼이 나타날 때 자동으로 눌러 줍니다(트레이 메뉴에는 이 항목이 없습니다). 화면을 건드리지 않고, 못 건너뛰는 광고는 그대로 재생됩니다. 일반 Chrome 탭 창(`... - Google Chrome`)과 `--app=` 위젯 창(`... - YouTube`)을 모두 유튜브 창으로 인식하고, 건너뛰기 버튼은 한국어·영어 이름을 정규식으로 비교합니다. 실제 창 제목·버튼 이름은 `-Diagnose`로 출력해 확인할 수 있습니다. 실행 중인 감시 프로세스는 서비스 탭의 `youtube-ad-skip` 항목에서 확인할 수 있습니다. 확인 간격은 `youtube.adSkip.pollSeconds`로 바꿀 수 있습니다.

`tray-config.json`의 `youtube.autoResume.enabled`가 켜져 있으면 이어서 시청 팝업 자동 해제·비활성 탭 광고 일시정지 자동 재개 감시(`youtube-auto-resume.ps1`, 별도 프로세스, 트레이 메뉴 항목 없음)도 트레이와 함께 시작됩니다. 이어서 시청 팝업("동영상이 일시중지되었습니다. 이어서 시청하시겠어요?")은 먼저 미디어 세션(SMTC) 재생으로 시도하고, 재생이 재개되지 않고 유튜브 창이 이미 전면일 때만 `예`/`Yes` 버튼을 눌러 닫습니다. 배경 창이면 포커스를 뺏지 않도록 누르지 않습니다. 예전 `youtube.resumePrompt` 키도 전환 호환으로 읽습니다. 실행 중인 감시 프로세스는 서비스 탭의 `youtube-auto-resume` 항목에서 확인할 수 있습니다.

## 키보드 매크로 (`macros.py`)

붙여넣기가 막힌 로그인 창처럼 키보드 입력을 순서대로 넣어야 하는 곳을 위해, 입력 순서를 파일로 적어 두고 실행하는 로컬 매크로 도구입니다. 표준 라이브러리만 쓰고, Windows에서는 Win32 `SendInput`으로 키를 보내며 클립보드를 건드리지 않습니다.

- 단계 5종: `text`(문자열 `value` 입력), `secret`(비밀값 `ref` 입력), `key`(키 한 번·조합 — `tab`·`enter`·`space`·`backspace`·`escape`·방향키·``ctrl+` ``), `sleep`(밀리초 대기, 최대 30000), `voice`(음성 입력 시작→종료 인지까지 대기). `voice`의 `backend`는 어댑터로 교체합니다 — 기본 `dummy`(`duration_ms` 뒤 종료 가정), `state-file`(공유 파일 `tmp/voice-state.txt`를 1차 신호로 활성→종료 전이 인지 — `IDLE`이면 진단 `stage`가 남아 있어도 완료, `voice-state.txt`가 없거나 알 수 없는 값일 때만 `tmp/voice-diagnostics.json`의 `stage`로 대신 판단), 새 방식은 `macros.register_voice_backend()`로 등록합니다. `timeout_ms`(기본 30000) 안에 끝나지 않으면 실패하고 다음 단계를 실행하지 않습니다. 예: `voice-enter` 매크로(``ctrl+` `` → `voice` → `enter`). `macros.example.json` 형식의 `{"macros": {이름: {"description": "...", "steps": [...]}}}`로 정의합니다.
- 설정 파일 기본 경로는 `tools/silent-hub/.runtime/state/macros.local.json`(git 추적 제외)입니다. `macros.example.json`을 복사해 값을 채웁니다. 설정 파일은 UTF-8이며 PowerShell 5.1이 붙인 BOM이 있어도 읽습니다.
- 명령: `list`(목록) · `validate`(검사) · `run <name>`(기본 dry-run) · `run <name> --apply`(실제 입력). 공통 옵션은 `--config <경로>`·`--json`입니다.
- 비밀값: `secret`의 `ref`는 `env:<환경변수>` 또는 `dpapi:<이름>`만 받습니다(`dpapi:`는 `.runtime/state/secrets/<이름>.dpapi`, 없으면 `tools/bw-session/Get-SilentSecret.ps1`). 결과·로그·`--json` 출력에는 비밀값 대신 `***`만 남고, dry-run은 비밀값을 읽지 않습니다.
- 실제 키 입력(`SendInput`)과 `dpapi:` 복호화는 Windows 전용이고 다른 OS에서는 `validate`·`list`·dry-run만 되며, Windows 실기 입력은 아직 미검증입니다.
- TUI·웹 `Macros` 탭에서도 이 도구를 그대로 씁니다(목록·검증 상태·dry-run 미리보기, 실제 입력은 명시적 확인 뒤에만). 웹 실행은 `tray-config.json`의 `macros.webApply`가 `true`일 때만 켜집니다.

```bash
mkdir -p tools/silent-hub/.runtime/state
cp tools/silent-hub/macros.example.json tools/silent-hub/.runtime/state/macros.local.json
python tools/silent-hub/macros.py validate
python tools/silent-hub/macros.py list
python tools/silent-hub/macros.py run example-env-login          # dry-run
python tools/silent-hub/macros.py run example-env-login --apply  # 실제 키 입력
```

Windows PowerShell에서는:

```powershell
New-Item -ItemType Directory -Force "$HOME\silent_sdk\tools\silent-hub\.runtime\state" | Out-Null
Copy-Item "$HOME\silent_sdk\tools\silent-hub\macros.example.json" "$HOME\silent_sdk\tools\silent-hub\.runtime\state\macros.local.json"
python "$HOME\silent_sdk\tools\silent-hub\macros.py" validate
```

## 뮤즈 음성 토글 매크로

Windows에서 뮤즈 앱에 음성 메시지를 녹음해 보내는 일을 두 번의 실행으로 나눠 하는 도우미입니다. 첫 실행은 뮤즈 앱을 켜거나 최소화 창을 복원해 1번 모니터 가운데로 가져와 앞에 보여 주고 음성 녹음 버튼을 누릅니다. 두 번째 실행은 녹음을 끝내고 전송 버튼을 눌러 보냅니다. 트레이 전역 단축키 `Ctrl+Alt+M`이 `tray-status.ps1`의 숨김 자식 PowerShell로 `tools/silent-hub/control-chat-ui/muse-voice-toggle.ps1 -Action toggle`을 실행하며, PowerShell에서 직접 실행할 때는 같은 명령을 씁니다. 실행 중 다시 누르면 건너뛰고, 실패·시간 초과는 트레이 알림으로 알려 줍니다. 버튼 위치는 뮤즈 앱을 연 뒤 `-Action inspect`로 확인해 `tmp/muse-voice-config.json`에 적습니다. 자세한 사용법과 설정 항목은 [control-chat-ui 안내](control-chat-ui/README.md)에 있습니다.

## 숨겨진 이스터 에그 (DOOM)

Services 화면에서 `iddqd`를 빠르게 입력하면 터미널용 오리지널 둠(`doom-ascii`)이 실행됩니다. `doom-ascii`는 소리를 지원하지 않으며, 실행 파일과 게임 데이터(WAD)는 저장소에 넣지 않습니다.

- 준비물: `doom_ascii` 실행 파일(Windows는 `doom_ascii.exe`)과 본인 소유의 `DOOM.WAD`(또는 무료 shareware `doom1.wad`)를 `~/.silent-hub/doom/`(Windows `%USERPROFILE%\.silent-hub\doom\`)에 둡니다.
- 폴더·파일 위치는 환경변수 `SILENT_HUB_DOOM_DIR`·`SILENT_HUB_DOOM_WAD`로 바꿀 수 있고, 글자 크기는 `SILENT_HUB_DOOM_SCALING`(기본 3, Windows 구형 `cmd.exe`는 4)으로 정합니다.
- 공식 내려받기: https://github.com/wojciech-graj/doom-ascii/releases
- 준비물이 없으면 안내 화면이 뜨고, 거기서 `y`를 눌렀을 때만 공식 릴리스에서 `doom_ascii` 실행 파일을 내려받습니다(WAD는 직접 준비). 아무 키나 누르면 TUI로 돌아옵니다.

## 실행

로그인할 때 자동으로 켜지도록 Windows 작업 스케줄러에 `silent-hub` 작업을 등록해 두었습니다. 이미 떠 있으면 두 번째 실행은 바로 종료되어 아이콘이 겹치지 않습니다.

```powershell
Start-ScheduledTask -TaskName 'silent-hub'
Stop-ScheduledTask -TaskName 'silent-hub'
Get-ScheduledTask -TaskName 'silent-hub' | Select-Object TaskName, State
```

## 파일

- `core.py`: 서비스·프로세스·SSH 상태 조회, 제어, 버전 계산(git CalVer)·자체 업데이트(`check_update`, `apply_update`), 페어링 주소(`get_pair_urls`), 음성 상태(`voice-state`), agent-bridge 채팅(`send_agent_chat`), Nexus 채팅 로그 영속화(`chat_log_append`·`chat_log_load`), 음성 백엔드(`get_voice_status`/`switch_voice_backend`), 화면 전환 설정(`load_tui_keybindings`), OS 어댑터 재노출, 시스템 리소스 조회(`get_system_resources`)가 모인 공용 코어 진입점입니다 (표준 라이브러리 전용, CLI·TUI·웹·트레이 공용). 구현은 책임별 `core_config.py`·`core_update.py`·`core_status.py`·`core_service.py`·`core_voice.py`·`core_voice_backend.py`·`core_net.py`·`core_chat.py`·`core_tui_settings.py`·`core_errors.py`로 나뉘고 `core.py`가 모든 공개/비공개 이름을 재수출합니다. 조회·폴백 실패는 오류 표시 정본 `core_errors`가 stderr `[core] <source> failed: <요약>` 로그와 상태 응답의 `errors` 목록으로 함께 남기며, 요약의 비밀값·토큰은 `mask_chat_secrets`로 가립니다.
- `core_errors.py`: 오류 표시 정본(`record`·`clear`·`status_errors`·`error_summary`·`shared_store_path`). 비밀값을 가린 한 줄 요약, `[core] <source> failed:` 로그, TUI 상태 화면이 읽는 활성 오류 목록(`tmp/hub-errors.json` 공유 저장소 포함)을 한 곳에서 만듭니다.
- `hub-errors.ps1`: Windows 트레이·브리지 런처가 같은 `tmp/hub-errors.json`에 오류를 쓰고 지우는 `Write-HubError`·`Clear-HubError`와 비밀값 마스킹(`ConvertTo-HubErrorText`)입니다.
- `cli.py`: `core.py` 위의 경량 CLI 진입점입니다 (`python cli.py status|ssh|start|stop|version|check-update|pair|voice-status|voice-switch|voice-ensure|theme|theme-set|image-preview|detect-protocol [--json]`).
- `term_image.py`: 터미널 이미지 미리보기의 단일 정본 모듈입니다. `detect_protocol()`(환경 변수 기반 Kitty·iTerm2·Sixel·하프블록 감지)과 `render_image()`(프로토콜별 직렬화), 단독 CLI(`python term_image.py <path> [--protocol auto|kitty|iterm2|sixel|halfblock] [--cols N] [--rows N] [--detect]`)를 제공합니다. `Pillow`는 있으면 쓰고 없으면 하프블록은 안내 문구를, Kitty는 PNG 직접 전송을 씁니다.
- `tui.py`: `core.py` 위의 무의존성 경량 TUI의 진입점입니다 (`python tui.py [--once|--screensaver-once|--voice-once]`). Nexus·Services·Storage·SSH·Tasks·Agents·Reason·Phones·M11·Macros·Settings 화면, 두벌식 한글 단축키(`[한]/[EN]` 배지), 공용 터미널 크기 클램핑, 코드레인·뉴럴 오브, Windows `ReadConsoleInputW` 입력을 지원합니다. 화면 렌더링은 `tui_style.py`·`tui_screensaver.py`·`tui_voice.py`·`tui_nexus.py`·`tui_monitor.py`·`tui_repo.py`·`tui_m11.py`·`tui_shell.py`로 나뉘어 있고, `tui.py`가 모든 공개 이름을 재수출합니다.
- `tui_doom.py`: TUI의 숨은 이스터 에그(`iddqd`) 감지기(`IddqdDetector`)와 `doom-ascii` 런처(`launch_doom`)입니다. 에셋 탐색(`~/.silent-hub/doom/`·`SILENT_HUB_DOOM_DIR`·`SILENT_HUB_DOOM_WAD`), 실행 인자 구성(`build_doom_command`), 안내 화면, `y` 동의 시에만 공식 릴리스에서 `doom_ascii` 받기(`download_doom_ascii`)를 맡습니다. 바이너리·WAD는 저장소에 넣지 않습니다.
- `tray.py`: `pystray` 기반 크로스플랫폼 트레이 런처입니다. 서비스 상태·시작/중지, 음성 백엔드 전환, 테마(가능할 때), Nexus 웹 열기, 종료를 `core.py` 호출로 제공합니다.
- `platform_ops.py`: 크로스플랫폼 OS 어댑터입니다. `psutil` 우선 조회(`iter_processes`, `find_listening_ports`, `has_psutil`), Windows·macOS·Linux 예약 작업 어댑터(`get_platform_adapter`), 공통 실행 도우미(`run_powershell`, `terminate_process`, `open_web_widget`, `restart_tray`)를 제공합니다. 시스템 리소스 조회(`get_system_resources`)도 여기 있습니다.
- `control-chat-ui/window_probe.py`: 창 캡션 조회·검색 단일 어댑터(`list_windows`, `find_window_by_caption`, `platform_backend`)입니다. Windows는 기존 PowerShell 조회, macOS는 `osascript`, Linux는 `wmctrl`/`xdotool`/AT-SPI 폴백을 씁니다.
- MCP 연결·해제는 캡션과 별도로 윈도우 트레이 풍선(정본 `Show-TrayNotice`, 허브 업데이트 알림과 같은 경로·Windows 알림음)으로도 알립니다. `remote-mcp/mcp_caption.py`가 `tmp/mcp-session-event.json`에 단조 증가 `seq`를 쓰면 트레이 1초 타이머가 새 `seq`만 골라 띄웁니다(`remote-mcp/README.md`의 "연결·해제 트레이 알림" 참고).
- `control-chat-ui/caption_posix.py`: POSIX 데스크톱용 공용 캡션 오버레이입니다(Windows `caption.ps1`과 같은 `tmp/voice-caption.json` 계약).
- `requirements-hub.txt`: `tray.py`·`platform_ops.py`의 선택 의존성(`pystray`, `Pillow`, `psutil`)입니다.
- `platform-windows/tray-status.ps1`: Windows 네이티브 아이콘 프로그램 본체입니다. Windows Job Object(`KILL_ON_JOB_CLOSE`)로 강제 종료 시 고아 프로세스를 방지하며, 더블클릭 시 TUI를 싱글톤으로 열고(이미 떠 있으면 새 창 없이 기존 창을 최소화에서 `SW_RESTORE`로 복원한 뒤 1번 메인모니터 작업 영역 정중앙으로 옮기고 `SetForegroundWindow`로 앞으로 가져오며, 실패하면 `AttachThreadInput` 폴백을 쓰고, 트레이가 종료되면 함께 종료) 새 TUI 창도 같은 중앙 계산으로 배치합니다(`Set-TuiWindowCentered`). 작업 영역은 WinForms `WorkingArea` 대신 Win32 `MonitorFromPoint({0,0}, MONITOR_DEFAULTTOPRIMARY)` + `GetMonitorInfoW`의 `rcWork`를 써서 `GetWindowRect`·`SetWindowPos`와 같은 좌표계(DPI 배율이 다른 모니터 구성 포함)로 계산하고, 이동 뒤 `GetWindowRect`로 실제 위치를 다시 확인해 2px 넘게 어긋나면 한 번 재보정합니다. 1번 모니터에서 최대화된 창은 크기·상태를 유지한 채 그대로 두고(`reason=maximized-primary`), 다른 모니터에서 최대화된 창은 `SW_RESTORE`로 복원해 1번 모니터 중앙으로 옮기며, 창 핸들이 0이거나 `PseudoConsoleWindow` 같은 숨은 콘솔(Windows Terminal 호스팅)이면 중복 실행 없이 진단 정보(프로세스명·핸들·클래스·제목·좌표)만 남깁니다. 모든 결과는 콘솔 로그와 함께 `tmp\logs\tray-events.log`에 `tui-center`·`tui-center-skip`·`tui-focus`·`tui-handle-zero` logfmt 이벤트(`hwnd`·`pid`·`before`·`after`·`work_area`·`reason` 등)로 기록됩니다. 업데이트 확인 시 로딩 툴팁과 기존 TUI 자동 종료를 처리하고, 실패·건너뜀은 팝업 없이 `Write-TrayError`(로그 + `tmp/hub-errors.json`)로 남깁니다. 트레이 메뉴에는 상태 요약 1줄과 이상 경고만 두고 개별 프로세스 목록은 두지 않습니다.
- `platform-windows/layout-fix-lib.ps1`·`layout-fix.ps1`: PowerToys Workspaces 창 보정 공용 모듈과 수동 실행 진입점입니다. 트레이가 같은 모듈을 dot-source해 자식 PowerShell 없이 `PowerToys.WorkspacesCLI.exe`를 비동기로 실행하고 종료 후 저장된 창 rect를 다시 맞춥니다(비동기 DPI 재조정은 최대 2회 재보정, 결과·소요 시간은 `tmp/logs/tray-events.log`에 logfmt로 기록).
- `core_repo_size.py`: 저장소 폴더별 용량을 깊이 조절해 보여 주는 서브기능입니다.
- `safe_pull.py`: 뒤처졌을 때만 fast-forward로 당기는 자동 pull 정본입니다. 트레이 업데이트 확인, 웹 업데이트, webhook 수신기가 모두 이 모듈 하나를 씁니다. 로컬 변경이 있어도 건너뛰지 않습니다. 들어올 변경과 겹치지 않으면 그대로 둔 채 당기고, 겹치면 자동 보관(`git stash`) 후 당겨서 복원합니다. 복원이 충돌하면 원래 상태로 되돌리고 `conflict`로 알리며 로컬 변경은 그대로 남습니다. 앞서거나 갈라졌으면 `diverged`로 멈추고 병합·리베이스하지 않습니다. 기본은 미리보기(`behind`)이고 `--apply`를 줘야 실제로 당깁니다(`updated`). 결과는 JSON 한 줄로 출력합니다. `python tools/silent-hub/safe_pull.py --repo <경로> --branch main [--apply]`
- `safe_pull_receiver.py`·`run-safe-pull-receiver.ps1`: github-push-webhook Worker의 서명된 push 알림을 받아 `safe_pull.py`를 실행하는 로컬 수신기(8788)와 그 실행기입니다. desktop에서는 예약 작업 `safe-pull-receiver`가 로그온 때 헤드리스로 `-Apply` 실행해 실제 fast-forward pull까지 합니다. 토큰은 Vaultwarden에서 읽고, 로그는 `tmp/logs/safe-pull-receiver.log`에 남기며 공용 `silent-log` 회전 상한(1 MB × 3개 보관, 회전본 14일)으로 회전합니다.
- 유튜브 위젯 싱글톤 자동재생·일시정지와 광고 스킵·자동 재개 감시는 공용 모듈 `tools/silent-hub/youtube/`를 씁니다 (PhoneBox와 공용).
- `scrcpy/`: 안드로이드 폰 화면을 PC 창에 띄워 마우스·키보드로 제어하는 서브모듈입니다. 폰 무선 디버깅을 켜고 같은 Wi-Fi에 두면 찾아서 연결합니다. 아이콘 오른쪽 클릭 메뉴의 `📱 안드로이드 폰 연결`로도 실행할 수 있습니다. 사용법은 [scrcpy/README.md](scrcpy/README.md)를 보세요.
- `monitor-server.py`: 아이폰 모니터 페이지 서버입니다. 아이콘 프로그램이 함께 띄웁니다. TUI 웹 페이지(11탭 `core.VIEW_ORDER` 순서, Storage는 독립 탭)도 같은 서버의 `/tui` 경로로 서빙합니다. 느린 연결은 15초 만에 정리하고 요청 본문은 256 KiB까지만 받으며(초과 413·형식 오류 400), 인증이 필요한 변경 요청은 본문을 읽기 전에 인증을 확인하고 화면 조회 중 실패한 내용은 마스킹해 로그로 남깁니다.
- `web/`: 웹 서브모듈입니다. `web/tui_page.py`가 TUI 웹 페이지와 프레임 렌더링, Storage·M11 목록(`m11_payload`)·미리보기·2단계 쓰기 응답(`m11_write_payload`, 허용 루트 경계 검증)·3단계 에이전트 응답(`m11_agents_payload`·`m11_agent_payload`)을 맡고, 인증·포트는 모니터 서버와 같습니다. 자세한 내용은 [web/README.md](web/README.md)에 있습니다.
- `vm-ssh-heartbeat.py`: Muse VM에서 도는 SSH 상태 확인기입니다. 1분마다 장비별 SSH 접속을 확인해 이 컴퓨터에 `ssh-status.json`을 갱신합니다. VM이 재시작되면 다시 켜야 합니다.
- `monitor-token.txt`, `monitor-auth.json`: 토큰과 로그인 계정 해시가 들어 있는 로컬 파일입니다. 처음 실행·계정 생성 때 만들어지고 git에 올리지 않습니다.
- `tray-config.json`: 지켜보는 프로그램 목록, 확인 간격, 음성 백엔드, TUI 공통 설정(`tui.keybindings`, `tui.theme`, `tui.rain`)의 **기본값**입니다. 실행 중 바꾼 값은 `tmp/tui-state.json`·`tmp/voice-backend.json`에 두어 이 파일을 실행 중에는 고치지 않습니다. 필드 계약은 `tray-config.schema.json`입니다.

새 백그라운드 프로그램의 지켜보는 목록(`tray-config.json`) 등록 기준은 [device-and-setup.md §1](../../.silent/rules/device-and-setup.md#1-장비-작업-방식)에 있습니다. 개발·유지보수 규칙은 [AGENTS.md](../../AGENTS.md)와 [.silent/rules/README.md](../../.silent/rules/README.md)에 있습니다.

## YouTube 미디어 키 제어

- `GET /media`: 재생/일시정지·다음/이전 곡·볼륨 버튼 페이지. NAS PhoneBox 단축키/웹사이트 위젯에 `http://<desktop-tailnet-host>:8777/media`를 등록해 연다.
- `POST /api/media-key` `{action}`: `play-pause|next|prev|stop|volume-up|volume-down|mute`. 인증 필요(토큰/쿠키). 트레이 메뉴와 같은 공통 스크립트 `youtube/youtube-singleton.ps1`을 호출한다. `play-pause`는 유튜브가 없으면 공용 위젯 실행기로 위젯 창을 열어 재생하고, 있으면 토글한다.
