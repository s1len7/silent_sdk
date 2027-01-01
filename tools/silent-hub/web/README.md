# web

silent-hub 웹 서브모듈입니다. 모니터 서버(`../monitor-server.py`, 8777)가 아래 페이지를 서빙합니다.

- `page.html`: TUI 웹 페이지 셸(탭 버튼은 `__VIEW_TABS__` 자리표시자로 `core.VIEW_ORDER`·`tui.APP_SHELL_TABS`에서 생성, Storage는 Monitor 안 요약/상세). 상수는 서버가 `../tui.py`·`core`에서 주입합니다. 스타일·스크립트 자리(`__PAGE_CSS__`·`__PAGE_JS__`)는 `tui_page.build_page_source()`가 채웁니다.
- `page.css`: `<style>` 안에 들어가는 페이지 스타일(`--base-font`는 `__BASE_FONT__` 자리표시자).
- `page_*.js`: 페이지 스크립트를 역할별로 나눈 조각. `PAGE_JS_FILES` 순서가 곧 실행 순서이고, `tui_page.build_page_source()`가 이어 붙여 `<script>` 하나에 넣습니다.
  - `page_core.js`: 부트 상태·프레임 루프(`display`·`fetcher`)·터미널 그리기·`size()`·Nexus 레이아웃 상태 헬퍼
  - `page_controls.js`: 상단 바 버튼·테마 선택(팔레트 적용)·마이크/TTS·채팅 패널(첫 로딩은 `GET /api/chat` 영속 이력, 전송은 `POST /api/chat`)·키보드/마우스(서비스·SSH·예약 작업·에이전트 페이지의 공통 선택 `pageSel`·`Enter`)·채팅창 경계선 드래그
  - `page_monitor.js`: Monitor 탭(서비스·SSH·예약 작업·에이전트 프로세스)과 Storage 요약/상세(`/api/repo-size`). 페이지 선택 항목 목록(`pageItems`, 서버 `tui_pages.page_items`와 같은 순서 — `services`는 샌드박스가 맨 끝)과 `Enter` 동작(`pageEnter`)을 맡는다
  - `page_settings.js`: Settings 탭(로그인·토큰·음성 백엔드·화면 전환키·코드레인 기본값·테마)
  - `page_m11.js`: M11 탭(듀얼 패널, `/api/m11/list`·`/api/m11/preview`·`POST /api/m11/{copy,move,rename,mkdir,delete}`). 빠른 찾기·전체 선택/반전·정렬 방향·루트 전환·파일 미리보기 오버레이·2단계 파일 작업 모달(`#m11Op`, 복사 `C`/`F5`·이동 `M`/`F6`·이름 변경 `R`/`F2`·폴더 만들기 `K`/`F7`·삭제 `D`/`F8` 확인 후)을 담는다. 대화상자는 연 순간의 루트를 고정해 제출하고, 루트를 바꾸면 닫는다. 크롬·테두리·머리글·상태줄·메뉴 색은 활성 테마 팔레트(`SS.themePalette`)를 CSS 변수(`--m11-*`)로 적용하고, 파일명 확장자색(`m11Color`)은 오리지널 Mdir III 색(`SS.m11`) 그대로 둔다
  - `page_macros.js`: Macros 탭(등록된 매크로 목록·검증 상태·`미리보기` dry-run, `/api/macros`·`POST /api/macros/<name>/run`). 실제 키 입력 버튼은 `SS.macros.webApply === true`일 때만 그린다
  - `page_boot.js`: 활성 테마 팔레트 적용과 `requestAnimationFrame(display)` 시작
- `tui_page.py`: 페이지 조립(`build_page_source` — `page.html` 셸에 `page.css`·`page_*.js`를 끼워 원문 하나로 만들고 서버가 그대로 서빙), 프레임 렌더링, 상태·시스템 리소스(CPU·RAM·Disk·UP) 스냅샷 배경 갱신, Nexus 채팅 로그(`configure_chat_log`·`add_chat`, `core_chat.py` JSONL 정본 연동), Storage 페이로드(`repo_size_payload`), M11 목록(`m11_payload`·`m11_listing`, `REPO_ROOT` 경계 검증)·파일 미리보기(`m11_preview_payload`·`m11_preview`)·2단계 쓰기 응답(`m11_write_payload`, 허용 루트 목록 `m11_roots`, 조작 정본은 `tui_m11.py`), M11 확장자색 정본(`tools/m11-opentui/src/theme.ts`) 주입, 활성 테마 팔레트(`SS.themePalette`), `/api/resources` 응답.

탭 구성: `Nexus` · `Monitor` · `Services` · `SSH` · `Tasks` · `Agents` · `M11` · `Macros` · `Settings` (`core.VIEW_ORDER` 정본 순서, `SS["views"]`·상단 탭 버튼·숫자키 `1~9`와 1:1). `Storage`는 별도 탭이 아니라 `Monitor` 안의 가벼운 요약과 상세 토글(`d` 또는 요약 클릭, 옛 `?view=repo` 호환)입니다. 독립 채팅 탭은 없앴고 채팅은 `Nexus` 패널에만 있습니다. 구 GUI 모니터 탭은 없앴고 서비스 제어·업데이트·SSH·예약 작업·에이전트 프로세스는 `Monitor` 탭으로, 음성 백엔드·로그인/토큰 인증은 `Settings` 탭으로 옮겼습니다.

- 로딩 화면: 첫 데이터가 오기 전에는 화면 중앙에 `SILENT` 배너 + 스피너 + 하트비트 `LOADING`(`@keyframes loadingPulse` CSS 사인파 근사)을 보여 주고 로드 완료 시 바로 숨깁니다. 평소 Monitor에는 배너가 없습니다.
- Nexus 채팅창은 입력 포커스가 있을 때만 펼쳐지고, 바깥 클릭 등으로 포커스가 풀리면 1줄 바(`[□]`)로 자동 접힙니다. 바 클릭·`Tab`·`Enter`·`/`로 포커스를 잡으면 다시 펼쳐집니다.

- `M11` 탭: Mdir III 스타일 듀얼 패널 탐색기(1단계 `READ-ONLY`에서 2단계 `SAFE WRITE`로 확장). `GET /api/m11/list?path=...`(read_allowed 인증, 루트 경계 강제 — `..` 400·경계 이탈 403)와 `GET /api/m11/preview?path=...`(같은 인증·경계 검사, 최대 64KB·200줄, 바이너리 415)로 읽고, 2단계 쓰기는 `POST /api/m11/copy`·`/api/m11/move`(`src`·`dest`), `/api/m11/rename`(`src`·`name`), `/api/m11/mkdir`(`dest`), `/api/m11/delete`(`src`·`confirm:true`, 폴더는 `recursive:true`)입니다. 모든 쓰기 라우트는 `Origin`↔`Host` 검사 + `authenticated(query)`(토큰·로그인 쿠키·테일넷 — 루프백 `read_allowed` 불가)를 요구하고, 허용 루트(`roots`) 경계와 루트 디렉터리 보호를 강제하며 덮어쓰지 않습니다(대상 존재 409, 파일 복사는 `O_EXCL`, 서버 쓰기 직렬화). 1단계 읽기 확장: 영문자·`/` 빠른 찾기와 `Ctrl-L`/`n` 다음 결과, `a`/`Alt-U` 전체 선택·`*` 반전(`..` 제외), `o`/버튼 정렬 방향, `[`/`]` 루트 전환(허용된 `roots` 목록만), `v`/`F3` 파일 미리보기 오버레이. 2단계 키: 복사 `C`/`F5`, 이동 `M`/`F6`, 이름 변경 `R`/`F2`, 폴더 만들기 `K`/`F7`, 삭제 `D`/`F8`(확인 모달에서 `삭제`/`Enter`/`y`). 크롬·패널·헤더·상태줄 색은 활성 테마(`SS.themePalette` → CSS 변수 `--m11-*`)를 따르고, 파일명 확장자색은 오리지널 Mdir III 색을 유지합니다.
- Nexus 채팅 로그: `GET /api/chat?limit=N`(읽기 허용 검증, 기본 100·최대 200)이 `tmp/nexus-chat.jsonl`의 마스킹된 최근 대화를 돌려주고, `POST /api/chat`이 대화를 보내고 사용자·답장 줄을 같은 파일에 기록합니다. TUI(`tui.py`)와 같은 `core_chat.py` 정본을 씁니다.
- `Settings` 탭: `tray-config.json` 단일 정본 편집. 테마(`/api/theme`), 음성 백엔드(`/api/voice`), 화면 전환키·저사양 코드레인 기본값(`GET`/`POST /api/settings`, `core.save_tui_settings` 원자적 UTF-8 저장, POST는 `authenticated(query)` 검증).
- `Monitor` 탭: 미니멀 3단(요약 1줄·상태 점 목록·Storage 요약). 선택한 항목만 상세/제어 버튼을 보여 주고, Storage는 요약 클릭/`d`로 상세 드릴다운을 펼칩니다(`/api/repo-size`는 종전 경로 유지).
- `Services`·`SSH`·`Tasks`·`Agents` 페이지: `w`/`s`·`k`/`j`·`↑`/`↓`로 선택(`pageSel`)을 옮기고 `Enter`로 실행합니다. 선택 값은 서버가 프레임을 그릴 때 쓰는 `sel` 하나뿐이라 강조된 행과 `Enter` 대상이 항상 같습니다. `Services` 맨 끝 `Windows Sandbox` 행의 `Enter`는 `/api/start`로 샌드박스만 실행하며(이미 실행 중이면 `already-running`) `/api/stop`은 거부합니다.
- `Macros` 탭: `GET /api/macros`로 설정 검증 상태와 목록 요약(이름·스텝 수·설명·`hasSecret`, 텍스트 값·비밀값·ref 없음)을 받고 `미리보기` 버튼이 `POST /api/macros/<name>/run`(기본 dry-run)의 마스킹 trace로 표시합니다. 실제 키 입력은 `tray-config.json`의 `macros.webApply: true`일 때만 버튼이 나타나고 2단계 confirm + `X-Silent-Tray-Action: macros-apply` 헤더를 붙입니다. 모든 POST는 `Origin`↔`Host`를 검사합니다.

인증: 테일넷 안 기기는 로그인 없이 허용하고, 그 밖은 토큰·쿠키·아이디 로그인을 씁니다.
