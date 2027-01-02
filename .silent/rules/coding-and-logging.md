# 코딩·주소·주석·로그 규칙 (How)

> 이 문서는 루트 `AGENTS.md`의 설계·구현·문서·로그에 대한 상세 절차 정본이다. 충돌하면 `AGENTS.md`를 따르고 충돌 내용을 사용자에게 보고한다.

## 1. 가독성·단순성 기준

- **가독성 기준**: 함수·조건문은 한 가지 역할만 맡고, 중첩은 3단 이내로 유지하며, 매직 넘버·모호한 약어 대신 의미가 드러나는 이름을 쓸 것. 성능·제약·기존 패턴 일관성이 더 중요하면 그 이유를 코드나 커밋 메시지에 남기고 선택할 것
- **오캄의 면도날 기준**:
  1. 실제 발생 가능한 실패·보안·데이터 손실 지점만 예외 처리할 것
  2. 그 밖의 추측성 방어 코드, 불필요한 추상화, 일회성 래퍼·설정은 넣지 않을 것
- **유지보수 용이한 구조**: 화면·문서·로직처럼 성격이 다른 코드는 파일 단위로 분리하고, 한 파일이 비대해지면 기능 단위로 나눌 것. 변경끼리 부딪히는 조합(인증 경로, 공용 캐시, 좁은 화면 등)은 검증 범위에 포함할 것.
- **레거시 공용화**: 레거시·기존 코드를 가져와 쓸 때는 복사해 중복 파일을 만들지 말고 공용 모듈 하나로 합쳐 양쪽이 쓰게 할 것. 기존 동작(모드·호출 방식)은 보존할 것.
- **범용성**: 특정 장비·용도에 묶지 말고 범용으로 설계·구현하며, 조정 가능한 값은 파라미터로 뺄 것.
- **중앙집중·싱글톤**: 정본 한 곳·중복 구현 금지, 구현 차이는 어댑터 분리 ([design-patterns](../../docs/guides/design-patterns.md)).

## 2. 주소·호스트명 규칙

- 주소는 IP 주소 대신 호스트명(hostname)으로 쓰는 것을 기본으로 할 것 (코드, 설정, 명령, 문서, 답변 모두):
  - **자기 자신**: `127.0.0.1`·`::1` 대신 **`localhost`** *(Windows에서 IPv6 `::1` 지연이나 서버 바인딩 불일치가 확인된 예외에서는 `127.0.0.1`을 쓰고 이유를 남길 것)*
  - **내부망 장비**: **`<hostname>`** 또는 mDNS 이름인 **`<hostname>.local`** *(단, 부팅 직후 mDNS 준비 전에 기동되는 서버 `bind()` 주소는 `0.0.0.0` + 방화벽 제한 또는 고정 IP를 우선 검토)*
  - **Tailscale 장비**: MagicDNS 이름인 **`<hostname>.<tailnet>.ts.net`**
- 접속할 장비에서 그 호스트명이 실제로 주소로 풀리는지 확인한 뒤에만 호스트명으로 안내하고, 확인하지 못했거나 풀리지 않으면 IP 주소로 안내하면서 호스트명으로는 안 된다고 함께 적을 것
- **장비 호스트 이름 규칙**: 영문 소문자·숫자·하이픈(`-`)만 쓸 것 (예: `silent-pi4-display`). 대문자와 밑줄(`_`)은 쓰지 않음 (SSH `Host` 별칭 대소문자 구분 및 표준 호스트명 제약). 새 장비나 이름을 새로 정할 때 적용하고, 기존 장비 이름은 사용자 확인 없이 바꾸지 않음
- **상대 위치별 주소**: 안내하는 쪽과 요청자의 위치(같은 내부망·Tailscale·외부)에 맞는 주소를 골라 제공할 것

## 3. 주석 언어

- 주석은 한글로 작성할 것
- 장비 `AGENTS.md`에 다른 규칙이 있으면 그것을 따름 (예: `desktop`의 `.ps1`은 BOM 있을 때 한글 주석 허용, `irm | iex` 진입 스크립트는 ASCII만)

## 4. 언어별 코딩 스타일

- **Python**: [PEP 8](https://peps.python.org/pep-0008/)
  - 문자열 보간은 f-string을 사용할 것. 보간 없는 상수 문자열은 그대로 둘 것
  - 불필요한 제어문자 사용은 피할 것 (예: `print("message1\nmessage2")` 대신 `print("message1"); print("message2")`)
- **PowerShell**: [PowerShell Practice and Style Guide](https://poshcode.gitbook.io/powershell-practice-and-style/), `PSScriptAnalyzer` 기본 규칙
  - 사용자가 탐색기에서 직접 더블클릭으로 실행할 `.ps1` 도구는 기본 설정에서 메모장이 열릴 수 있으므로 같은 이름의 `.bat` 래퍼(`powershell -NoProfile -ExecutionPolicy Bypass -File ...`)를 함께 두고, 실행 결과를 확인할 수 있도록 마지막 줄에 항상 `pause`를 넣을 것
  - PowerShell에서 Python 호출: 검증 없는 bare `python`/`python3` 직접 호출은 금지하고, Microsoft Store 스텁(`%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe`)을 피하도록 공용 `tools/shared/lib-python.ps1`의 `Resolve-PythonExe`(`.venv` → 설치본 → `py -3` → `python3` → `python`, WindowsApps 경로 제외·`-c pass` 검증)로 찾은 인터프리터만 호출할 것 (회귀 검사: `tests/test_ps_python_resolver.py`)
- **Bash**: [Google Shell Style Guide](https://google.github.io/styleguide/shellguide.html), `ShellCheck` 경고 없음
- **Docker**: compose 파일의 컨테이너 이미지 태그는 가능한 ① `LTS` → ② `stable` → ③ `latest` 순서로 고를 것 (공식 릴리스 페이지·문서에서 확인)
- **DB 표 열 순서**: (필요할 경우 index·기본키), timestamp, 나머지 열 순으로 만들 것
- 스타일 가이드와 `AGENTS.md`·장비 `AGENTS.md`가 충돌하면 `AGENTS.md`·장비 `AGENTS.md`를 우선함

## 5. 개발환경·버전·호환성

- 코딩 작업을 지시할 때는 개발환경을 지시서에 명시할 것: 언어와 버전, 런타임, OS, 주요 의존성 버전. 버전을 적지 않으면 받는 쪽이 임의로 가정하게 됨
- 특히 Python은 버전마다 문법과 표준 라이브러리가 크게 달라지므로, 최소 지원 버전과 개발·시험 버전을 함께 적을 것 (예: Python 3.11 이상, 개발·시험 3.12). 최소 지원 버전보다 새 문법·기능은 쓰지 말 것
- 호환 범위를 명시할 것: 지원 OS(Windows·Linux·macOS)와 언어 버전 범위. 범위 밖 환경에서만 되는 기능은 쓰지 말고, 기술적으로 불가능하면 예외로 두고 사유를 보고할 것
- 버전은 실제 장비에서 확인한 값으로 적을 것. 기억이나 최신 버전으로 넘겨짚지 말 것
- 의존성을 추가할 때는 버전 고정 방식(requirements, lock 파일 등)과 최소 버전을 함께 정할 것

## 6. 로그 및 콘솔 출력 규칙

- **공용 라이브러리 필수**: 신규·수정 셋업 스크립트(`devices/*/scripts/setup-*`)와 `tools/` 도구는 직접 `Write-Host`·자체 타임스탬프 함수를 새로 만들지 말고 **`tools/silent-log/`** (`silent-log.sh`의 `log_console`, `silent-log.ps1`의 `Write-LogConsole`, `silent_log.py`, `bat-log.bat`의 `start`·`step`·`end`)를 사용한다. (단독 실행·`curl` 실행 안전을 위해 못 찾을 때만 폴백 함수를 둔다. `source lib.sh`로 간접 로드되는 경우는 예외.)
- **필수 로그 4지점** (비밀값 제외, `event=` 키로 구분):
  1. **시작·종료** (`info`): `event=start|exit`, 주요 인자·모드
  2. **상태 전환·분기** (`info`): `event=state_change`, `from`→`to`와 이유
  3. **외부 경계 호출** (`info`·`debug`): HTTP·프로세스·파일·UI 호출의 결과 코드와 소요 `ms`
  4. **실패·예외·폴백** (`warn`·`error`): 대상·원인·`reason` 포함. 무음 `except`·`catch` 금지 (사유 주석·`silent-log-exception:` 없이 비우지 않음, `.githooks/check-silent-log.sh` 검사)
- 설계 정본: [`docs/architecture/setup-log-format.md`](../../docs/architecture/setup-log-format.md) / 강제 검사: [`.githooks/check-silent-log.sh`](../../.githooks/check-silent-log.sh)
- 로그와 콘솔 출력 메시지는 모두 영어로 작성할 것
- 수준은 **4개만** 사용: `debug`(문제 분석용 상세), `info`(정상 진행), `warn`(계속 진행 가능한 이상), `error`(작업 실패). `trace`·`fatal` 등은 쓰지 않음 (프로그램 종료 오류도 `error`를 남기고 종료)
- 메시지는 한 줄로 무엇을 했고 결과가 어떤지 대상 이름·값과 함께 쓸 것 (비밀값 금지)
- 파일 로그는 `silent-log` 모듈(`Write-LogfmtFile` 등)로만 쓰고 직접 이어 붙이지 말 것(예외는 사유 주석, `.githooks/check-silent-log.sh` 검사).
- 파일 로그는 **logfmt**(`키=값` 공백 구분 한 줄)로 쓸 것:
  - 키 순서: `ts`(ISO 8601, 시간대 포함), `level`, `msg` 우선 + 필요한 키(`host`, `module`, `event` 등)
  - 예: `ts=2026-10-29T20:57:12.958+09:00 level=info msg="Container started" host=silent-pi4-display module=magic_mirror`
  - 공백·`"`·`=`가 들어간 값은 큰따옴표로 감싸고, 값 안의 `"`는 `\"`로 이스케이프할 것
  - 같은 의미에는 어느 로그에서나 같은 키 이름을 쓸 것
  - 원본 파일 로그는 logfmt 그대로 두고, 사람이 읽는 표시(`2026-12-23 17:14:08.380 [info] {{msg}}`)는 뷰어·분석기가 변환해 보여 줄 것
  - 콘솔 출력은 다음 한 줄 형식을 기본으로 쓸 것:
    - **`YYYY-MM-DD HH:MM:SS.mmm [silent_sdk][<tool_name>] <msg>`** (로컬 시간, 밀리초 3자리, 영문 메시지, 비밀값 금지)
    - 예: `2026-12-24 10:02:15.342 [silent_sdk][agentpeerchat] running profile=cline interval=10s`
  - 이미 있는 로그(예: `setup.log`) 형식은 사용자 확인 없이 바꾸지 않음

## 7. `tools/` 설정·폴더 구조 표준

- **저장소 내부 전용**: 모든 `tools/`의 실 설정·상태·런타임 파일은 저장소(`~/silent_sdk`) 바깥(`%LOCALAPPDATA%`, `~/.config` 등)에 만들지 않는다.
- **표준 경로**: 실 설정은 **`tools/<tool>/config.json`**, 예시는 비밀값 없는 **`tools/<tool>/config.example.json`**으로 같은 폴더에 둔다.
- **`.runtime/` 단일 격리**: 코드와 로컬 산출물을 분리해, 실행 로그(`.runtime/logs/`)·상태/커서/캐시(`.runtime/state/`)·내보내기 산출물(`.runtime/output/`)은 모두 **`tools/<tool>/.runtime/`** 아래에만 생성한다.
- **표준 레이아웃**:
  ```text
  tools/<tool>/
  ├── README.md
  ├── .gitignore            (config.json, secrets.local.json, .runtime/)
  ├── config.example.json   (추적 O)
  ├── config.json           (추적 X)
  ├── run.bat / run.sh      (사람용 원샷 실행 래퍼)
  ├── tests/                (단위 테스트)
  └── .runtime/             (추적 X: logs/, state/, output/)
  ```
- **커밋 차단**: `config.json`·`secrets.local.json`·`.env`·`.runtime/`는 해당 폴더 `.gitignore`에 반드시 등록한다.
- **기존 예외**: 이미 외부 경로·기존 폴더를 쓰는 도구는 추후 별도 이관하고, 신규 도구와 구조 변경 대상 도구부터 이 표준을 따른다.
- **실행 기록 위치**: 실행 중 쌓이는 임시 로그·감사 기록·상태 파일은 원칙적으로 `tmp/` 아래(실행 로그는 `tmp/logs/`)에 두고, 도구가 자기 폴더에 두는 경우에는 `tools/<tool>/.runtime/`처럼 `.gitignore`에 등록해 커밋 대상에 잡히지 않게 한다.

## 8. `README.md` 최신성 유지

- **디렉터리별 `README.md`**: 추적 파일이 있는 각 서브디렉터리에는 `README.md`를 둔다(내용을 이관해도 요약과 포인터로 유지). 새 디렉터리는 `.githooks/check-dir-readme.sh`가 검사하며, 예외는 `.agents/skills/<이름>`(`SKILL.md` 사용)·`upstream/`·`.github/`·`.gitkeep`만 추적하는 자리표시자 폴더다.
- 기능을 추가·변경하거나 같은 폴더의 동작·설정 파일을 수정할 때는 해당 폴더 및 연관된(상위·참조) `README.md`에도 변경 내용을 함께 반영한다. 세부 값은 복붙하지 말고 정본 파일 링크로 위임하며, `pre-commit`은 미갱신 시 경고(`warn`)만 출력한다.
- **새 프로젝트·모듈·서비스 등록**: 새 프로젝트·모듈·서비스를 만들면 같은 턴에 상위 `README.md` 목록에도 등록하고, 등록 여부를 diff로 확인한 뒤 보고한다 (`.githooks/check-project-registration.sh` 검사).

## 9. 도구 표시명·태스크명·실행 래퍼

- 도구 표시명·작업 스케줄러 이름 등 리브랜딩 대상 문자열은 설정 파일 또는 단일 상수 1곳에만 두고 코드에 중복 하드코딩하지 않는다.
- 코드 주석·독스트링·상수명에는 참고한 외부 제품·서비스명을 적지 않고 기능·스타일 표현만 쓴다.
- 같은 TUI의 여러 뷰는 화면 크기 상·하한을 공용 상수/함수 1곳에서 계산한다.
- **`tools/` 원샷 실행 래퍼**: `tools/`의 모든 도구는 에이전트뿐 아니라 사람도 긴 명령을 외우지 않고 실행할 수 있도록, 플랫폼에 맞는 원샷 실행 파일(`run.bat` / `run.cmd` / `run.sh` 등)을 함께 제공한다. (Windows `.bat`/`.cmd`는 결과 확인을 위해 마지막 줄에 `pause`를 둔다.)
- **`tools/` 안전 실행 기본값**: 삭제·수정·외부 발송 등 되돌리기 어려운 도구는 기본값을 `dry-run`으로 두고 `--apply` 지정 시에만 실제 반영한다.
- **`tools/` 단위 테스트 동반**: 신규·수정 도구는 `tests/` 아래에 가짜 클라이언트·모킹 기반 단위 테스트(`test_*.py` 등)를 함께 둔다.
- **영향 범위 동반 수정**: 기능을 추가·수정할 때는 영향받는 관련 경로·동작도 함께 수정에 반영한다.

## 10. 파라미터 설계

- **파라미터 설계**:
  - 기존·외부 프로그램 설정 백업/연동: 원본 형식·단위·키 이름을 변환하지 말고 그대로 둔다 (예: PowerToys `rows-percentage`는 합 10000 정수 그대로). 단, 경로·사용자명·비밀값만 환경 치환(`~`, `%USERPROFILE%`, 환경변수/Vault)을 허용하고, 버전 의존값은 `_source` 등으로 출처를 남긴다.
  - 신규 자체 파라미터: 이름에 단위를 포함(`timeout_s`, `poll_ms`, `max_bytes`, `retry_count`)하고, 표준 형식(`ISO 8601`, `bool` 등)·안전한 기본값·시작 시 검증(실패 시 즉시 에러)을 둔다. 일반 설정(`config.json`/`config.example.json`)과 비밀값(환경변수/`secrets.local.json`)을 분리하며, 실제로 바뀔 값만 뺀다.

## 11. 경로 규칙 (문서 링크·스크립트)

- **하드코딩 금지**: 주소·경로·이름·수치처럼 환경마다 달라지는 값을 코드에 박지 않는다.
- **마크다운 문서 링크**: 문서끼리 가리키는 링크는 **상대경로(`../...md`)를 유지**한다 (GitHub·로컬 편집기·브랜치 미리보기·오프라인에서 모두 동작). 루트 기준 절대경로(`/docs/...`)나 `blob/main/...` URL로 바꾸지 않는다.
- **장비 전역 경로**: 장비·사용자 전역 설정·캐시·훅(`~/.claude/`, `~/.ssh/`, `~/.config/` 등)은 **`$HOME` 기준**으로 쓴다 (Windows PowerShell은 `$HOME` 또는 `$env:USERPROFILE`).
- **저장소 내부 경로 (`SILENT_SDK_DIR`)**: 저장소 안 리소스(`tools/...`, `devices/...`)를 참조하는 스크립트(신규 작성·리팩토링 대상)는 기본값을 **`$HOME/silent_sdk/`**로 두고, 예외 환경에서만 환경변수 **`SILENT_SDK_DIR`**로 재정의한다.
  - **해석 순서**: `SILENT_SDK_DIR`가 있으면 최우선, 없으면 `$HOME/silent_sdk/` (PowerShell은 `$env:SILENT_SDK_DIR` → `$HOME`/`$env:USERPROFILE` 아래 `silent_sdk`).
  - **sudo 실행**: `sudo`는 `HOME`을 `/root`로 바꾸므로, `SUDO_USER`가 있으면 그 사용자 홈 아래 `silent_sdk`를 기본값으로 삼는다 (`devices/pi4-2gb/setup.sh`의 `getent passwd "$SUDO_USER"` 방식, `getent`가 없는 macOS에서는 `dscl . -read /Users/"$SUDO_USER" NFSHomeDirectory` 또는 `eval echo ~"$SUDO_USER"`). `sudo`는 사용자 지정 환경변수를 넘기지 않으므로 재정의는 `sudo SILENT_SDK_DIR=/path/to/silent_sdk bash ...`처럼 명령 앞에 붙여 넘긴다.
  - **재정의 대상**: 다른 드라이브·임시 클론(`tmp/silent_sdk_*`)·CI처럼 기본값과 다른 위치에서 실행할 때만 쓴다. CI에서는 `export SILENT_SDK_DIR="$GITHUB_WORKSPACE"`(또는 워크플로 `env:`의 `${{ github.workspace }}`)처럼 실행 스크립트에 전달되게 지정한다.
  - **기본값은 한 곳에서만 계산**: 같은 경로 계산을 스크립트마다 복붙하지 말고 공통 상수·헬퍼 1곳에 둔다.
- **금지·회피**:
  - 깊은 형제 상대경로(`..\silent-log`, `..\..\bw-session` 등)를 새로 쓰지 않는다. 자기 스크립트 폴더 안의 리소스만 스크립트 위치 기준 상대경로로 쓴다.
  - OS 사용자별 절대경로(`C:\Users\<user>\...`)를 하드코딩하지 않는다.
  - 기존 스크립트의 깊은 상대경로는 별도 이관 작업에서 바꾸며, 이 규칙 적용과 함께 전면 교체하지 않는다.

## 12. 외부 응답의 원본 필드 보존

- **원본 필드 보존**: 외부 도구·API·CLI의 응답을 파싱·정규화할 때는 화면에 보여 주지 않는 필드까지 좁은 하드코딩 허용 목록으로 버리지 말고, **비밀값을 제외한 모든 원본 필드를 보존**할 것(예: 항목 dict의 `raw` 필드·최상위 `meta`). 표시·계산에 쓰는 대표 필드는 정규화하되, 원본 응답은 함께 남겨 나중에 필요할 때 꺼내 쓸 수 있게 한다.
- **비밀값은 항상 가림**: 토큰·API 키·비밀번호·인증 헤더·쿠키·자격 증명은 저장·표시 전에 항상 제거하거나 `***`로 가린다. 키 이름이 비밀값을 뜻하면 값을 가리고, 일반 문자열 값 안에 섞인 토큰·Bearer 헤더·JWT 패턴도 가린다.
- **값을 지어내지 않음**: 원본 응답에 없는 필드는 비워 두거나 `-`로 표시한다. 저장소 정본(프로파일·설정)에서 추론·매핑한 값이 있으면 외부 응답에서 온 값과 구분해 표시한다.
- **구조화 출력 우선**: 외부 도구가 JSON 같은 구조화 출력을 지원하면 산문·표 스크레이핑보다 구조화 출력을 먼저 쓴다. 산문 폴백은 구조화 출력이 없을 때만 쓰고, 안내·범례·푸터 문장을 데이터 행으로 오인하지 않게 행 모양을 검증한다.
