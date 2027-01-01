# m11-opentui

> **상태:** PoC — `silent-hub` M11 탭이 쓰는 확장자색·표시형식(`src/theme.ts`, `src/config.ts`, `src/fs.ts`)의 정본을 겸한다(UI 테마 자체는 `silent-hub` `core.THEMES`가 정본).

## 목적

Mdir III 감성의 듀얼 패널 터미널 파일 관리자를 OpenTUI(`@opentui/core`)로 다시 만들어 보는 PoC다.
Go로 만든 [Mdir III 터미널 파일 관리자](../m11/README.md)는 그대로 두고, 같은 화면 감각과 색·키·파일 조작을 TypeScript와 OpenTUI의 Flexbox 레이아웃으로 확인하는 것이 목표다.

- 파란 VGA 바탕, 이중선 테두리의 좌/우 두 패널
- 상단 경로 바, 하단 상태줄과 펑션키 메뉴
- `Tab`으로 패널 전환, 선택한 항목을 반대 패널 디렉터리로 복사·이동, 확인 모달을 거쳐 삭제
- 색·키맵·설정·표시 형식은 한곳(`src/theme.ts`, `src/keymap.ts`, `src/config.ts`, `src/fs.ts`)에 모으고 `src/app.ts`는 그것을 참조만 한다.

## 실행

필요 환경: Bun 1.3.14 이상 권장 (`@opentui/core` 0.9.19의 `engines.bun` 기준).
Node.js는 26.4.0 이상과 `--experimental-ffi`에서만 동작하지만, 이 PoC의 스크립트와 테스트는 Bun 기준이다.

```bash
cd tools/m11-opentui
bun install
bun run src/app.ts [시작-디렉터리]   # 인자를 생략하면 현재 디렉터리
```

- `bun run start`는 현재 디렉터리에서 시작한다.
- Windows x64에서는 `bun install`이 선택적 의존성 `@opentui/core-win32-x64`를 함께 설치한다.
  다른 OS는 `@opentui/core-linux-x64`, `@opentui/core-darwin-x64`, arm64용 패키지가 같은 방식으로 붙는다.
- `node_modules/`는 `.gitignore` 대상이고, 잠금 파일 `bun.lock`은 저장소에 포함돼 있다.

### 검사

```bash
bun test            # fs·keymap·theme·config 단위 테스트
bun run typecheck   # tsc --noEmit
```

## 조작 키 (PoC 범위)

| 키 | 동작 |
| --- | --- |
| `Tab` | 활성 패널 전환 (비활성 패널은 테두리·제목이 흐려짐) |
| `↑`/`↓`, `k`/`j` | 항목 이동 |
| `PageUp`/`PageDown`, `Home`/`End` | 쪽 이동·처음·끝 |
| `Enter` | 폴더 진입 (`..`에서는 상위로) |
| `Backspace` | 상위 디렉터리로 이동 |
| `Space` | 현재 항목 선택 토글 후 다음 항목으로 이동 |
| `Alt+U` | 보이는 항목 전체 선택 |
| `*` | 선택 반전 |
| `F5` | 선택(없으면 현재) 항목을 반대 패널 디렉터리로 복사 |
| `F6` | 같은 대상을 반대 패널 디렉터리로 이동 |
| `F8` | 확인 모달을 띄우고 삭제 (`Enter`/`Y` 확인, `Esc`/`N` 취소) |
| `q`, `F10` | 종료 |
| `Esc` | 모달 닫기, 메인 화면에서는 선택 해제 |

Go `tools/m11`과 달리 이 PoC에서는 `F5`/`F6`/`F8`을 파일 작업에 쓴다.
Go 원본은 `F2`~`F9`를 사용자 지정·에이전트 슬롯(`config.go`의 `Agents`)으로 매핑하므로, 에이전트 연동을 붙일 때 키 충돌을 다시 정해야 한다.

## 파일 구성

```text
tools/m11-opentui/
  README.md
  package.json          @opentui/core, scripts(start/test/typecheck)
  bun.lock
  tsconfig.json
  .gitignore            node_modules/
  src/
    app.ts              OpenTUI 듀얼 패널 TUI (레이아웃·입력 처리·화면 갱신)
    theme.ts            VGA 팔레트·UI 테마·확장자별 원본 색 정본
    keymap.ts           Mdir III 기본 키맵 정본
    config.ts           설정 기본값·M.CFG 스키마 상수·패널 폭·문구 정본
    fs.ts               파일시스템 유틸·패널 행 포맷 정본
    fs.test.ts          fs 단위 테스트
    keymap.test.ts      키맵 단위 테스트
    theme.test.ts       테마·확장자 색 단위 테스트
    config.test.ts      설정 기본값·M.CFG 상수 단위 테스트
```

## 테마와 공통화 원칙

- **색 정본은 `src/theme.ts`**: `tools/m11/internal/ui/ui.go`의 VGA 팔레트와 스타일을 그대로 옮겼다.
  - 배경 `#0000AA`, 상단·하단 바 `#00AAAA` 바탕에 흰 글자·노란 번호, 경로·상태줄은 회색 바탕에 검은 글자
  - 활성 패널 테두리 `#55FFFF`/노란 제목, 비활성 패널 `#00AAAA`/회색 제목
  - 선택 막대 `#FF5555` 바탕에 검은 글자, 선택 항목은 흰 글자 굵게
  - 확인 모달은 `#55FFFF` 이중선 테두리와 `#0000AA` 바탕
- **확장자 색은 Go `ui.go`의 `nameStyle`을 그대로 유지**한다.

  | 대상 | 색 | Go 스타일 |
  | --- | --- | --- |
  | `exe`, `com` | `#55FF55` | `execStyle` |
  | `bat`, `cmd` | `#FFFF55` | `batStyle` |
  | `doc`, `txt`, `md`, `hlp` | `#00AAAA` | `docStyle` |
  | `zip`, `go`, `ts`, `json` 등 기타 확장자 | `#AAAAAA` | `fileStyle`(기본) |
  | 디렉터리 | `#AA5500` | `dirStyle` |

  이 표는 `src/theme.test.ts`가 값까지 검증한다.
- **키 정본은 `src/keymap.ts`**: OpenTUI의 키 이름(`return`, `escape`, `space`)을 정규화해 Mdir III 키로 해석하고, 확인 모달 키도 여기서 관리한다.
- **설정·표시 정본은 `src/config.ts`**: 기본 설정은 Go `internal/config/config.go`의 `Default()`(편집기, F2~F9 에이전트 슬롯, QCD 10칸)를 옮긴 값이고, `MCFG_SCHEMA`는 `internal/config/mcfg.go`의 `OriginalConfig` 구조 상수를 옮긴 값이다. 패널 폭·행 구성·모달 크기·문구도 여기 모아 `app.ts`에 색상·키·폭 리터럴을 두지 않는다.
- **파일 조작·행 포맷 정본은 `src/fs.ts`**: `listDir`, `formatSize`, `formatEntry`, `formatHeader`, `copyEntry`, `moveEntry`, `deleteEntry`, `parentDir`, `safeJoin`.

## Go `tools/m11`과의 비교

| 항목 | Go `tools/m11` | `tools/m11-opentui` PoC |
| --- | --- | --- |
| 런타임 | Go 단일 실행 파일 | Bun 1.3.14+ + `@opentui/core` |
| UI | Bubble Tea + lipgloss | OpenTUI Flexbox |
| 패널 | 파일 목록 창과 드라이브 목록(동적 다열 코드 보관) | 좌/우 고정 듀얼 패널 |
| 테마·확장자 색 | `internal/ui/ui.go` | 같은 값을 `src/theme.ts`에 이식 |
| 기본 키 | `Alt` 조합 + `F2`~`F9` 에이전트 슬롯 | `Tab`·`↑↓`/`jk`·`Enter`·`BS`·`Space`·`F5`/`F6`/`F8`·`q`/`F10` |
| 복사·이동 대상 | 목적지 입력 프롬프트 | 반대 패널의 현재 디렉터리 |
| 파일 실행 | 텍스트 파일 뷰어·외부 실행 | 미구현(파일에서 `Enter` 시 안내만 표시) |
| 정렬·숨김 토글·이름 변경·폴더 만들기 | 지원 | 미구현 |
| 설정 | `M11.CFG` 읽기, `M.CFG` 일부 해석 | `config.go` 기본값만 내장 |
| 에이전트 연동 | F2~F9 슬롯 | 미구현 |

이 PoC는 `tools/m11/` Go 원본을 수정하지 않고 별도 폴더(`tools/m11-opentui/`)에 만든 구현이다.

## 미구현과 향후 계획

- `.mcfg`(원본 `M.CFG`) 읽기: `src/config.ts`의 `MCFG_SCHEMA` 상수만 두었고 실제 해석·적용은 아직 없다. 적용하면 `ui.go`/M.CFG 팔레트와 확장자 색을 사용자 설정으로 덮어쓸 수 있어야 한다.
- Windows 드라이브 목록: `[C:]`, `[D:]` 같은 드라이브 나열과 `Shift+드라이브 문자`, `[`·`]` 전환은 아직 없다. 현재 상단 우측의 `Volume [C_DRIVE]` 표기와 `formatVolumeLabel`만 있다.
- IME 실기 검증: 한글·일본어 IME 입력과 파일명 표시는 Linux pty에서 UTF-8 표시 폭만 확인했다. Windows Terminal·명령 프롬프트에서 IME 조합 입력은 실기 검증이 필요하다.
- 에이전트 연동: Go `config.go`의 `Agents` 슬롯(`cline`, `devin`, `junie`, `codex`, `claude` 등)을 화면에서 실행하고 결과를 보여 주는 흐름은 아직 없다.
- 그 밖에 이름 변경(`F2`), 폴더 만들기(`F7`), 정렬(`Alt+N/E/S/T`), 숨김 파일 토글, 드라이브 전환, 파일 실행·뷰어, 마우스 조작은 PoC 범위 밖이다.

## 검증 현황 (2026-12-31)

- Linux x64, Bun 1.3.14: `bun test` 36개 통과, `bun run typecheck` 통과.
- 실제 pty(120×30, 80×20)에서 실행해 초기 화면, 패널 전환, 선택, 복사·이동·삭제 확인 모달, 창 크기 변경을 캡처로 확인했다. 테마·확장자 색의 실제 셀 색상값도 pty 캡처로 대조했다.
- 미확인: Windows x64 실기(`@opentui/core-win32-x64`) 실행, Windows 콘솔의 펑션키 전달, 한글 IME 조합 입력.
