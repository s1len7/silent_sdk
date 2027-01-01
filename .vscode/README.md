# .vscode

VS Code 워크스페이스 공통 설정 파일을 두는 폴더다.

## 워크스페이스 설정

- 설정 파일: [settings.json](settings.json) (이 저장소를 열 때만 적용되고 사용자 설정보다 우선)
  - 저장·줄바꿈: 끝 공백 제거, 끝 빈 줄 1개, 기본 LF (`[markdown]` 끝 공백 유지·자동 줄바꿈, `[shellscript]` UTF-8·LF, `[powershell]` UTF-8 BOM·CRLF)
  - 파일 연결: `.githooks/{pre-commit,commit-msg,pre-push}` → `shellscript`
  - 보안·터미널: `python.terminal.useEnvFile: false` (루트 `.env` 자동 주입 차단), Windows 기본 터미널 `Command Prompt`
  - Git: `autofetch: "all"`, `confirmForcePush: true`, 커밋 제목 길이 안내 `72`
  - 제외: 탐색기에서 `__pycache__/`·`*.pyc`·회전 로그 꼬리 `*.log.[0-9]*` 숨김, 감시·검색에서는 `logs/`, `tmp/`, `node_modules/`, `__pycache__/`, `*.log.[0-9]*` 제외
  - 읽기 전용: `llms.txt` (자동 생성 파일 실수 편집 방지, 수정은 `tools/gen-llms-txt/gen_llms_txt.py` 재실행으로)
  - 기타: `workbench.startupEditor: "none"`
- 세부 값·주석의 정본은 [settings.json](settings.json)이며, 프로그램 전역 설정(예: `telemetry.telemetryLevel`)은 사용자 설정에 둔다.

## 추천 확장

- [extensions.json](extensions.json): 이 저장소를 열 때 VS Code가 설치를 권하는 확장 목록
  - `ms-vscode.powershell` — PowerShell 스크립트(`.ps1`) 편집, PSScriptAnalyzer 검사
  - `ms-python.python` — Python(`tools/`, `tests/`) 편집·실행
  - `timonwong.shellcheck` — 셸 스크립트(`.githooks/`, `devices/**/*.sh`) ShellCheck 검사
  - `editorconfig.editorconfig` — [.editorconfig](../.editorconfig) 규칙 적용
  - `tamasfe.even-better-toml` — TOML(`*.toml`) 편집
  - `redhat.vscode-yaml` — 워크플로·compose·설정 YAML(`*.yml`/`*.yaml`) 검증

## 설정 여는 방법

| 기능 | 단축키 |
| --- | --- |
| 설정 화면 (사용자·워크스페이스 탭) | `Ctrl+,` |
| 워크스페이스 설정 JSON | 명령 팔레트(`Ctrl+Shift+P`) → `Preferences: Open Workspace Settings (JSON)` |
| 사용자 설정 JSON | 명령 팔레트 → `Preferences: Open User Settings (JSON)` |
| VS Code 기본값 보기 (읽기 전용) | 명령 팔레트 → `Preferences: Open Default Settings (JSON)` |
