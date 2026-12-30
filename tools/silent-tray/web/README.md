# web

silent-tray 웹 서브모듈입니다. 모니터 서버(`../monitor-server.py`, 8777)가 아래 페이지를 서빙합니다.

- `page.html`: TUI 웹 페이지(Nexus·Monitor·M11·Settings 4탭, Storage는 Monitor 안 요약/상세). 상수는 서버가 `../tui.py`에서 주입합니다.
- `tui_page.py`: 페이지 조립, 프레임 렌더링, 상태·시스템 리소스(CPU·RAM·Disk·UP) 스냅샷 배경 갱신, Storage 페이로드(`repo_size_payload`), M11 읽기 전용 목록(`m11_payload`·`m11_listing`, `REPO_ROOT` 경계 검증), M11 색 정본(`tools/m11-opentui/src/theme.ts`) 주입, `/api/resources` 응답.

탭 구성: `Nexus` · `Monitor` · `M11` · `Settings` (`SS["views"]`와 1:1, 숫자키 `1~4`). `Storage`는 별도 탭이 아니라 `Monitor` 안의 가벼운 요약과 상세 토글(`d` 또는 요약 클릭, 옛 `?view=repo` 호환)입니다. 독립 채팅 탭은 없앴고 채팅은 `Nexus` 패널에만 있습니다. 구 GUI 모니터 탭은 없앴고 서비스 제어·업데이트·SSH·예약 작업·에이전트 프로세스는 `Monitor` 탭으로, 음성 백엔드·로그인/토큰 인증은 `Settings` 탭으로 옮겼습니다.

- 로딩 화면: 첫 데이터가 오기 전에는 화면 중앙에 `SILENT` 배너 + 스피너 + 하트비트 `LOADING`(`@keyframes loadingPulse` CSS 사인파 근사)을 보여 주고 로드 완료 시 바로 숨깁니다. 평소 Monitor에는 배너가 없습니다.
- Nexus 채팅창은 입력 포커스가 있을 때만 펼쳐지고, 바깥 클릭 등으로 포커스가 풀리면 1줄 바(`[□]`)로 자동 접힙니다. 바 클릭·`Tab`·`Enter`·`/`로 포커스를 잡으면 다시 펼쳐집니다.

- `M11` 탭: Mdir III 스타일 듀얼 패널 읽기 전용 탐색기. `GET /api/m11/list?path=...`(read_allowed 인증, `REPO_ROOT` 경계 강제 — `..` 400·경계 이탈 403)만 쓰고 복사·이동·삭제 같은 파괴적 조작은 넣지 않습니다(`READ-ONLY` 배지로 표시).
- `Settings` 탭: `tray-config.json` 단일 정본 편집. 테마(`/api/theme`), 음성 백엔드(`/api/voice`), 화면 전환키·저사양 코드레인 기본값(`GET`/`POST /api/settings`, `core.save_tui_settings` 원자적 UTF-8 저장, POST는 `authenticated(query)` 검증).
- `Monitor` 탭: 미니멀 3단(요약 1줄·상태 점 목록·Storage 요약). 선택한 항목만 상세/제어 버튼을 보여 주고, Storage는 요약 클릭/`d`로 상세 드릴다운을 펼칩니다(`/api/repo-size`는 종전 경로 유지).

인증: 테일넷 안 기기는 로그인 없이 허용하고, 그 밖은 토큰·쿠키·아이디 로그인을 씁니다.
