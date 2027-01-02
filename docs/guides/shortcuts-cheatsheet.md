# 단축키 치트시트 (`shortcuts-cheatsheet.md`)

`Win + Z`처럼 자주 쓰지만 막상 헷갈리는 Windows·브라우저·터미널·macOS 대응·`silent-hub` TUI 단축키를 한 페이지에 모은 치트시트입니다.

> 폰에서는 표를 좌우로 스크롤하지 않아도 되도록 2열로 단순화했습니다.

## 1. Windows 11 창 관리 · 시스템

| 단축키 | 동작 |
| --- | --- |
| `Win + Z` | **Snap Layouts** 열기 (화면 분할 배치 선택) |
| `Win + ← / →` | 현재 창을 왼쪽·오른쪽 절반에 맞추기 |
| `Win + ↑ / ↓` | 창 최대화 / 복원·최소화 |
| `Win + D` | 바탕화면 보기 / 되돌리기 |
| `Win + E` | 파일 탐색기 열기 |
| `Win + Shift + S` | 캡처 도구(영역 지정) |
| `Win + V` | 클립보드 기록 열기 |
| `Win + .` | 이모지·기호 패널 |
| `Win + L` | 화면 잠금 |
| `Win + Tab` | 작업 보기 (열린 창·가상 데스크톱) |
| `Win + Ctrl + D` | 새 가상 데스크톱 만들기 |
| `Win + Ctrl + ← / →` | 가상 데스크톱 전환 |
| `Alt + Tab` | 창 전환 |
| `Ctrl + Shift + Esc` | 작업 관리자 바로 열기 |

## 2. 브라우저 & 일반 편집

| 단축키 | 동작 |
| --- | --- |
| `Ctrl + L` | 주소창 포커스 |
| `Ctrl + T` / `W` | 새 탭 / 현재 탭 닫기 |
| `Ctrl + Shift + T` | 방금 닫은 탭 다시 열기 |
| `Ctrl + Tab` / `Shift + Tab` | 다음·이전 탭 이동 |
| `Ctrl + F` | 페이지·문서 내 검색 |
| `Ctrl + Shift + V` | 서식 없이 붙여넣기 |
| `Ctrl + ← / →` | 단어 단위로 커서 이동 |
| `Ctrl + Home / End` | 문서 맨 처음 / 맨 끝 |

## 3. VS Code & 터미널(PowerShell / bash)

| 단축키 | 동작 |
| --- | --- |
| `` Ctrl + ` `` | VS Code 통합 터미널 토글 |
| `Ctrl + P` | 파일 빠른 열기 |
| `Ctrl + Shift + P` | 명령 팔레트 |
| `Ctrl + B` | 사이드바 토글 |
| `Alt + ↑ / ↓` | 현재 줄 위·아래 이동 |
| `Ctrl + D` | 같은 단어 다음 항목 선택 (터미널: EOF) |
| `Ctrl + R` | 터미널 명령 기록 역검색 |
| `Ctrl + C` | 실행 중인 명령 중단 |
| `Ctrl + L` | 터미널 화면 지우기 |

## 4. macOS 대응 키 빠른 비교

| Windows | macOS |
| --- | --- |
| `Ctrl` (복사·저장·찾기 등) | `⌘` (Command) |
| `Ctrl + C` (터미널 중단) | `⌃ + C` (Control) |
| `Alt` | `⌥` (Option) |
| `Alt + Tab` | `⌘ + Tab` |
| `Win + Shift + S` | `⌘ + Shift + 4` |
| `Win + L` | `⌃ + ⌘ + Q` |

## 5. `silent-hub` TUI (`tools/silent-hub/tui.py`)

한글(두벌식) 입력 상태여도 같은 위치의 영문 단축키로 동작합니다. 탭은 `Nexus` · `Services` · `Storage` · `SSH` · `Tasks` · `Agents` · `Reason` · `Phones` · `M11` · `Macros` · `Settings` 열한 개입니다. 공통 제어키 표는 `tui_keys.py` 하나가 정본입니다.

### 공통 제어키 (모든 탭)

| 키 | 동작 |
| --- | --- |
| `←` / `→` | 이전 / 다음 탭 순환 (`tray-config.json` `tui.keybindings` 설정 키, 기본 `left`/`right`) |
| `Tab` / `Shift + Tab` | 다음 / 이전 탭 |
| `1` ~ `9` | 앞의 아홉 탭(`Nexus` ~ `M11`) 바로 열기 |
| `W`/`S` · `↑`/`↓` · `j`/`k` | 목록 위·아래 이동 (두벌식 자모 포함) |
| `Enter` | 선택 항목 실행·열기 |
| `r` | 새로고침 (Settings는 `tray-config.json` 재읽기) |
| `Esc` / `q` | Services로 복귀 (Services에서는 종료) |
| `/` | Services 필터 · M11 파일 찾기 |

- 10·11번째 탭(`Macros` · `Settings`)은 숫자키 대신 `Tab` · `← / →` · 탭 바 클릭으로 간다(웹은 숫자키 `1` ~ `11`).
- 텍스트 입력·모달 상태(Settings 키 캡처, `Phones` 페어링 입력, M11 작업·에이전트·미리보기·도움말·찾기, Services 필터, Nexus 채팅 포커스)에서는 위 탭 전환 키를 가로채지 않는다.
- `M11`은 예외다: `←`/`→`는 그리드 열 이동(탭 전환은 `Shift + ← / →`, `Tab`, 숫자키), `↑`/`↓`·`j`/`k` 행 이동, `q`는 빠른 찾기 문자(`Esc`/`Alt+X` 복귀), 영문자 입력이 빠른 찾기라 `W`/`S`는 이동에 쓰지 않는다.

### 탭별 주요 키

| 탭 | 키 |
| --- | --- |
| `Nexus` | 채팅 포커스 중 `Enter` 전송·`Tab` 포커스/접힘·`Esc` Services. 블러 상태 `m` Services · `r` 코드레인 · `Enter`/`/` 포커스 |
| `Services` | `Enter` 켜기/끄기 · `r` 새로고침 · `/` 필터 · `l` 로그 · `u` 업데이트 · `d` Storage · `Space`/`m` 스크린세이버 · `Esc`/`q` 종료 |
| `Storage` | `W`/`S`·`↑`/`↓`·`j`/`k` 이동 · `Enter`/`l` 열기 · `Backspace`/`h` 상위 · `g` .git · `t` 정렬 · `r` 스캔 · `Esc`/`q` Services |
| `SSH` · `Tasks` · `Agents` · `Reason` | `W`/`S`·`↑`/`↓`·`j`/`k` 선택 · `Enter` 상세 · `r` 새로고침 · `Esc`/`q` Services |
| `Phones` | `W`/`S`·`↑`/`↓`·`j`/`k` 선택 · `Space` 선택 표시 · `Enter` 연결 · `a` 전체 연결 · `p` 페어링 · `r` 새로고침 · `Esc`/`q` Services |
| `M11` | `↑`/`↓`·`j`/`k`·`←`/`→`·`Home`/`End`/`PgUp`/`PgDn` · `Enter`/`l` 열기 · `Backspace`/`h` 상위 · `Space` 선택 · `t`/`o`/`x` 정렬·방향·숨김 · `r` 새로고침 · `/` 찾기 · `Ctrl + I`(Windows)/`Alt + I` 파일 찾기 · `Esc`/`Alt+X` 복귀 |
| `Macros` | `W`/`S`·`↑`/`↓`·`j`/`k` 선택 · `Enter` 미리보기 · `r` 새로고침 · `a` → `y` 실행 · `Esc`/`q` Services |
| `Settings` | `W`/`S`·`↑`/`↓`·`j`/`k` 선택 · `Enter`/`Space` 변경 · `r` 재읽기 · `Esc`/`q` Services |

- `M11` 목록은 단일 창 다중 열 그리드다. 한 열은 15행을 넘지 않아 창을 최대화해도 1열로 줄지 않고, 가로 폭에 따라 2~6열로 늘어난다.

### 자동 갱신 주기

| 보고 있는 탭 | 자동 갱신 |
| --- | --- |
| `Services` | 2초 |
| `Agents` | 2.5초 |
| `Nexus` | 3초 |
| `SSH` · `Tasks` · `Reason` · `Phones` | 5초 |
| `Storage` · `M11` · `Macros` · `Settings` | 자동 상태 조회 없음 (필요할 때 `r`) |

- 지금 보고 있는 탭만 갱신하며, SSH 상태 파일과 로그는 파일이 바뀌면 바로 반영된다. 웹은 보고 있는 탭이 없으면 상태 조회를 멈춘다.

### 캡션 · 창 위치

| 표시 | 의미 |
| --- | --- |
| 빨간 신호 점 · 빨간 캡션 | 녹음 중 또는 MCP 활성·요청 중 |
| 회색 신호 점 | MCP 연결 끊김 |
| 초록 신호 점 | 그 밖의 캡션 표시 상태 |
| 신호 점 없음 | 표시할 캡션 없음 |

- 트레이 아이콘을 더블클릭해 새로 연 TUI 창은 주 모니터 작업 영역 정중앙에 열린다(이미 열려 있으면 기존 창을 앞으로 가져온다).
- 자세한 동작·단축키 전체 표는 `tools/silent-hub/README.md`와 TUI `F1` 도움말을 본다.

### 스크린세이버 · 보이스 오버레이

| 키 | 동작 |
| --- | --- |
| `r` (두벌식 `ㄱ`) | 스크린세이버 코드레인 켜기/끄기 |
| `←` / `→` | 화면 전환 |
| `Esc` 등 그 밖의 키 | 스크린세이버 종료 후 복귀 |
