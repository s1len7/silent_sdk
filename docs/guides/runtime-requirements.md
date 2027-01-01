# 런타임·도구 요구사항 (단일 정본)

저장소를 로컬에서 작업하거나 CI를 돌릴 때 실제로 필요한 런타임과 외부 도구를 한 표로 정리한다. 온보딩 절차는 [CONTRIBUTING.md](../../CONTRIBUTING.md)를 보고, 로컬 훅의 검사 범위는 [.githooks/README.md](../../.githooks/README.md)를 본다.

## 1. 요구사항 표

| 도구 | 버전 · 무엇이 요구하나 | 실행 위치 | 빠른 설치 |
| --- | --- | --- | --- |
| **Python** | **3.12 이상**. 표준 라이브러리만으로 도는 `unittest` 스위트(`python3 -m unittest discover -s tests` 등), `.githooks/*`의 링크·참조·`llms.txt` 검사, `tools/`의 Python 도구 전반 | 로컬 + CI (`Python unit tests` 작업, `security.yml`의 `python-version: "3.12"`) | python.org 배포판. Windows는 `py -3`로 실행하거나 [setup-python.ps1](../../devices/desktop/scripts/setup-python.ps1)(3.12 사용자 설치, PATH 미추가) |
| **Pillow** | **>= 10.0** (선택). `term_image.py`의 이미지 미리보기(하프블록·Kitty PNG 변환)와 일부 테스트(`test_term_image.py`, 미설치 시 skip). 트레이(`tray.py`)는 같은 파일의 `pystray`·`psutil`도 쓴다 | 로컬만 (CI 미설치) | 가상환경 활성화(`python3 -m venv .venv` → `. .venv/bin/activate`, Windows는 `py -3 -m venv .venv` → `.venv\Scripts\activate`) 뒤 `python -m pip install -r tools/silent-hub/requirements-tray.txt` |
| **ShellCheck** | **0.12.0 고정** (CI 베이스라인 기준). `*.sh`를 스테이징하면 로컬 `pre-commit`이 실행 | 로컬(`*.sh` 변경 시) + CI (`bash syntax, line endings, ShellCheck`·`actionlint` 작업) | `koalaman/shellcheck` v0.12.0 릴리스 바이너리 (CI와 같은 배포판) |
| **PowerShell + PSScriptAnalyzer** | Windows PowerShell 5.1(`powershell.exe`) 또는 `pwsh`, **PSScriptAnalyzer 1.25.0**. `*.ps1`를 스테이징하면 로컬 `pre-commit`이 실행 | 로컬(`*.ps1` 변경 시) + CI (`PSScriptAnalyzer` 작업은 `pwsh`) | Windows 기본 PowerShell 또는 `pwsh`. 모듈은 `Install-Module PSScriptAnalyzer -RequiredVersion 1.25.0 -Scope CurrentUser -Force -SkipPublisherCheck` |
| **Git** | 2.x. 클론·훅·`git ls-files` 기반 검사, 줄바꿈(`.gitattributes`) 검사 | 로컬 + CI | Git for Windows. 저장소 장비는 고정 MinGit 버전([mingit-version.txt](../../devices/_shared/mingit-version.txt)) |
| **GitHub CLI (`gh`)** | PR·이슈·Actions 조회·생성 (에이전트 워크플로 [.agents/commands/gh.md](../../.agents/commands/gh.md)) | 로컬(에이전트 작업) + CI (`dependabot-auto-merge.yml`의 `gh pr review`·`gh pr merge`) | `winget install --id GitHub.cli` 또는 [setup-github-cli.ps1](../../devices/desktop/scripts/setup-github-cli.ps1), 그 뒤 `gh auth login` |
| **Node.js / npm** | **선택**. `node --test` 단위 테스트(`devices/cloudflare-worker/projects/*/test-worker.mjs`, `tools/ddns/manage-ddns.test.mjs`, `tools/silent-hub/agent-bridge/slack/bridge.test.mjs`)와 `node` 스크립트(`tools/ddns/manage-ddns.mjs`). `tools/diff-html/diff_html.py`의 렌더러(`diff2html-cli`, 없으면 `npx` 임시 실행) | 로컬만 (CI 작업 없음) | Node.js 22 이상([setup-devtools.md](../../devices/desktop/docs/setup-devtools.md)의 Node.js 절). `diff2html-cli`는 [setup-diff2html.ps1](../../devices/generic-windows/scripts/setup-diff2html.ps1)로 설치 |
| **Bun** | **1.3.14 이상 권장**. `tools/m11-opentui` **전용** (`bun install`·`bun run src/app.ts`·`bun test`) | 로컬만 (CI 작업 없음) | Bun 공식 설치. 사용법은 [tools/m11-opentui/README.md](../../tools/m11-opentui/README.md) |
| **Go** | **1.22 이상**. `tools/m11` **전용** (`go test ./...`·`go build`, [tools/m11/go.mod](../../tools/m11/go.mod)) | 로컬만 (CI 작업 없음) | go.dev 배포판 또는 [setup-go.ps1](../../devices/desktop/scripts/setup-go.ps1) |
| **Bitwarden CLI (`bw`)** | **선택**. Windows 시크릿 로더 [tools/bw-session/](../../tools/bw-session/README.md)(DPAPI 세션 키·Vaultwarden). 없으면 환경 변수·`.env`로 대체 | 로컬(Windows)만 | [setup-bitwarden-cli.ps1](../../devices/desktop/scripts/setup-bitwarden-cli.ps1) (Node.js 불필요) |
| **Tesseract OCR** | **선택(도구 한정)**. `tools/bank-statement-ocr`의 기본 엔진 구성(`rapidocr` + `tesseract`, `kor+eng`)이 요구한다. `tesseract` 실행 파일이 PATH나 Windows 기본 설치 경로에 없으면 변환에 실패한다 (기록된 버전 5.4.0.20240606) | 로컬(Windows)의 `tools/bank-statement-ocr` 실행 시만 | Windows용 Tesseract 설치. Python 패키지는 [pyproject.toml](../../tools/bank-statement-ocr/pyproject.toml) 의존성(`opencv-python`·`openpyxl`·`pypdfium2`·`pytesseract`·`PyYAML`·`rapidocr_onnxruntime`·`Pillow`·`tqdm`)을 도구의 `.venv`에 설치([README](../../tools/bank-statement-ocr/README.md)), 학습 데이터(`tessdata_best`)는 `tools/bank-statement-ocr/scripts/download-models.ps1`로 내려받는다 |
| **Docker + docker compose** | **선택**. `*compose.yaml`을 로컬에서 검증할 때. CI는 저장소의 모든 compose 파일을 `docker compose config`로 검사 | 로컬(compose 수정 시) + CI (`docker compose config` 작업) | Docker Desktop(Windows) 또는 Docker Engine(Linux) |

## 2. CI 전용 도구

표의 공유 도구(ShellCheck 0.12.0, `pwsh` + PSScriptAnalyzer 1.25.0, `docker compose`, Python 3.12)는 CI에서도 돌지만, 아래 도구는 CI에서만 쓰므로 로컬에 설치하지 않아도 된다.

- `static-checks.yml`: `actionlint` v1.7.12
- `security.yml`: `gitleaks`(gitleaks-action v3), `bandit` 1.9.4, `agentaudit` v0.1.30, `zizmor` v1.33.1
- `codeql.yml`: CodeQL (`javascript-typescript`, `actions`) · `lychee.yml`: lychee(주 1회 외부 링크 검사)

로컬 훅은 변경 파일만 초경량으로 검사하고, 전체 저장소 검증은 CI가 맡는다. 버전 핀을 바꿀 때는 CI 워크플로와 이 표·`CONTRIBUTING.md`의 안내를 같은 변경에서 맞춘다.
