# 2. 개발 도구 · 런타임 · 보안 (13개 항목)

> `devices/desktop/README.md`에서 분리한 셋업 상세 문서입니다. 전체 설치·공통 안내는 [README.md](../README.md), 문서 목록은 [README.md](README.md)를 봅니다.

## scrcpy

- Setup: [generic-windows/scripts/setup-scrcpy.ps1](../../generic-windows/scripts/setup-scrcpy.ps1) (winget `Genymobile.scrcpy`와 `Google.PlatformTools`(adb) 설치. 안드로이드 폰 화면을 desktop 창에 띄워 마우스·키보드로 제어. 전체 Setup에서 Sysinternals 다음에 실행)
  - 다시 실행 시: `scrcpy --version`과 `adb --version`이 모두 동작하면 건너뜀. 빠진 쪽만 설치
  - 텔레메트리: 없음. 연결한 폰하고만 통신
  - 업데이트: `winget upgrade --id Genymobile.scrcpy -e`와 `winget upgrade --id Google.PlatformTools -e`
  - 장비 연결: `tools\silent-tray\scrcpy\connect-scrcpy.ps1` 실행. 폰 무선 디버깅을 켜고 같은 Wi-Fi에 두면 찾아서 연결하고 창을 띄움. 처음 한 번만 폰의 페어링 코드 입력이 필요하고 이후에는 코드 없이 연결됨. 특정 폰만 열려면 `-Serial <시리얼에 포함된 글자> -Name <창 제목>` 지정 (시리얼에 그 글자가 포함된 폰이 전부 열리므로 겹치지 않을 만큼만 적으면 됨). 충전 중에는 화면이 꺼지지 않게 유지(`--stay-awake`)해 화면 꺼짐으로 무선 연결이 끊기는 것을 막음. 마우스 오른쪽 클릭은 뒤로 가기, 가운데 클릭은 홈

## Git

- Setup: [../generic-windows/scripts/setup-git.ps1](../../generic-windows/scripts/setup-git.ps1) (Windows 공통 스크립트, `-Edition Full`로 Git Bash 포함 정식판 최신 64-bit를 per-user 무인 설치. Claude Code 등 에이전트 훅이 Git Bash를 요구하므로 desktop은 MinGit이 아니라 정식판)
  - 다시 실행 시: 정식판 Git이 설치돼 있고 아래 전역 설정이 모두 같으면 건너뜀. MinGit만 있으면 건너뛰지 않고 정식판으로 교체함. 설치만 돼 있으면 빠진 설정만 적용
  - 전역 설정: `user.name`, `user.email`(GitHub noreply 주소로 비식별화), `init.defaultBranch=main`(새 저장소 첫 브랜치), `fetch.prune=true`(원격에서 지운 브랜치 정리), `pull.rebase=true` · `rebase.autoStash=true`(pull 시 직선 이력 유지 · 미커밋 수정 자동 보관/복원)


## GitHub CLI

- Setup: [scripts/setup-github-cli.ps1](../scripts/setup-github-cli.ps1) (winget `GitHub.cli`로 GitHub CLI(`gh`) 설치. 로그인이 장비에 자격 증명을 남기므로 빌린 PC용 generic-windows가 아니라 desktop에만 둠. 이슈·PR·Actions를 터미널에서 다루며, 에이전트도 같은 `gh`를 씀)
  - 다시 실행 시: `gh`가 설치돼 있고 텔레메트리가 꺼져 있으면 건너뜀. 텔레메트리만 켜져 있으면 그 설정만 복구
  - 텔레메트리: 기본 켜짐이라 `gh config set telemetry disabled`로 끔
  - 로그인: 첫 실행 때 대화형 터미널에서 `gh auth login` 1회. 로그인 전에는 공개 데이터만 조회 가능


## Python

- Setup: [scripts/setup-python.ps1](../scripts/setup-python.ps1) (현재 사용자용, `%LOCALAPPDATA%\Programs\Python\Python312`에 설치)
  - 다시 실행 시: Python 3.12와 모든 패키지가 설치돼 있으면 건너뜀. 패키지만 빠져 있으면 패키지만 설치
  - 버전: 가장 많이 쓰는 3.12 ([pypistats](https://pypistats.org/packages/pandas) 기준) 중 Windows 설치 파일이 있는 최신 패치 (3.12.10)
    - 3.12는 보안 수정만 받는 단계라 3.12.11 이후는 Windows 설치 파일이 없음. 버전은 스크립트의 `$minor`로 변경
  - PATH 환경변수에 추가하지 않음. `py -3.12`로 실행 (py 런처는 함께 설치됨)
  - 설치 후 tqdm, pandas, matplotlib, seaborn, scikit-learn, ipykernel, openpyxl, requests 설치


## Visual Studio Code

- Setup: [../generic-windows/scripts/setup-vscode.ps1](../../generic-windows/scripts/setup-vscode.ps1) (Windows 공통 스크립트, System Installer x64 최신 버전, PATH 추가, 탐색기 "Code로 열기" 메뉴)
  - 다시 실행 시: VS Code가 설치돼 있으면(PC 전체 또는 사용자 단위) 건너뜀
- 텔레메트리: 사용자 설정의 `telemetry.telemetryLevel = off`로 끔 (위 설정 단계)
- Setup: [../generic-windows/scripts/setup-vscode-extensions.ps1](../../generic-windows/scripts/setup-vscode-extensions.ps1) (Windows 공통 스크립트, 현재 사용자에 확정 목록 44개 확장 설치: 에이전트·Python·Jupyter·C/C++·원격·Docker 등)
  - 다시 실행 시: 44개 확장이 모두 설치돼 있으면 건너뜀. 빠진 확장만 설치
- Setup: [../generic-windows/scripts/setup-vscode-settings.ps1](../../generic-windows/scripts/setup-vscode-settings.ps1) (Windows 공통 스크립트, 사용자 설정 `%APPDATA%\Code\User\settings.json`에 `telemetry.telemetryLevel: "off"`(사용 데이터 전송 끄기)를 넣음, 다른 설정·주석은 그대로 둠)
  - 다시 실행 시: 값이 이미 `"off"`이면 건너뜀. 다른 값이면 그 값만 바꿈
- 기본 단축키

| 기능 | 단축키 |
| --- | --- |
| 명령 팔레트 | `Ctrl+Shift+P` 또는 `F1` |
| 설정 | `Ctrl+,` (JSON으로 열기: 명령 팔레트 → `Preferences: Open User Settings (JSON)`) |
| 키보드 단축키 설정 | `Ctrl+K` → `Ctrl+S` |
| 확장 | `Ctrl+Shift+X` |
| 파일 빠르게 열기 | `Ctrl+P` |
| 터미널 열기·닫기 | ``Ctrl+` `` |
| SSH 원격 접속 | 명령 팔레트 → `Remote-SSH: Connect to Host...` (`~\.ssh\config`의 Host 사용), 왼쪽 원격 탐색기 아이콘에서도 가능 |
| Python 인터프리터 선택 | 명령 팔레트 → `Python: Select Interpreter` |


## 작업표시줄 고정

- Setup: [scripts/setup-taskbar-pins.ps1](../scripts/setup-taskbar-pins.ps1) (기존 고정 유지, 뒤에 Chrome, VS Code, PuTTY, 캡처도구 고정)
  - 다시 실행 시: 정책을 다시 적용함. Home 에디션에서는 정책이 적용되지 않아 건너뜀

## 최적화 (광고·위젯 끄기)

- Setup: [../generic-windows/scripts/setup-optimization.ps1](../../generic-windows/scripts/setup-optimization.ps1) (Windows 공통 스크립트, 잠금화면 위젯·팁, 시작·설정 광고와 제안, 자동 설치 제안 앱, 뉴스 피드, 검색창 웹 검색, Copilot, 광고 ID, Game DVR, 투명 효과를 끔)
  - 다시 실행 시: 설정이 모두 적용돼 있으면 건너뜀

<!--
## Cursor

- 전체 셋업에서 비활성화됨. 설치 오류로 단계가 주석 처리돼 있음

- Setup: [scripts/setup-cursor.ps1](../scripts/setup-cursor.ps1) (공식 Windows x64 사용자 범위 설치 파일을 `%LOCALAPPDATA%\Programs\cursor`에 무인 설치)
  - 다시 실행 시: `%LOCALAPPDATA%\Programs\cursor\Cursor.exe`가 있으면 건너뜀 (Cursor가 스스로 업데이트)
- 텔레메트리: 사용자 설정의 `telemetry.telemetryLevel = off`로 끔 (위 설정 단계)
  - 최신 버전은 https://cursor.com/download 페이지의 다운로드 링크에서 읽음 (예: `3.27` → 3.27.22). 페이지 구조가 바뀌어 링크를 못 찾으면 FAIL
  - 설치 프로그램은 Inno Setup이라 `/VERYSILENT /LOG`로 무인 설치하고 로그를 `cursor-install.log`에 남김
- Setup: [scripts/setup-cursor-extensions.ps1](../scripts/setup-cursor-extensions.ps1) (현재 사용자에 확장 설치: Python `ms-python.python`, Microsoft 인증 게시자)
  - 다시 실행 시: 확장이 모두 설치돼 있으면 건너뜀. 빠진 확장만 설치
  - Remote - SSH·Remote Explorer는 넣지 않음: Cursor는 자체 원격 기능을 쓰므로 VS Code 원격 확장이 동작하는지 확인하지 못함
- Setup: [scripts/setup-cursor-settings.ps1](../scripts/setup-cursor-settings.ps1) (사용자 설정 `%APPDATA%\Cursor\User\settings.json`에 `telemetry.telemetryLevel: "off"`를 넣음, 다른 설정·주석은 그대로 둠)
  - 다시 실행 시: 값이 이미 `"off"`이면 건너뜀. 다른 값이면 그 값만 바꿈
  - 첫 실행 때 VS Code 설정을 가져오는 화면이 뜨면 넣어 둔 값이 덮어써질 수 있음. 그 경우 이 단계를 다시 실행
-->

## Docker + Docker Desktop

- Setup: [scripts/setup-docker.ps1](../scripts/setup-docker.ps1) (WSL 2 활성화 후 Docker Desktop 최신 버전 설치, docker-users 그룹 추가, 적용 후 재부팅)
  - 다시 실행 시: Docker Desktop이 설치돼 있고 사용자가 docker-users 그룹에 있으면 건너뜀. 그룹만 빠져 있으면 그룹만 추가
  - Docker Engine, CLI, Compose는 Docker Desktop에 포함


## Node.js

- Setup: [generic-windows/scripts/setup-nodejs.ps1](../../generic-windows/scripts/setup-nodejs.ps1) (관리자 권한 세션이면 nodejs.org 공식 MSI로 시스템 전체 설치, 아니면 공식 win-x64 zip을 `%LOCALAPPDATA%\Programs\nodejs`에 설치하고 사용자 PATH에 등록. 전체 Setup에서 Docker 다음, OpenCode보다 먼저 실행)
  - 다시 실행 시: Node.js 22 이상이고 `npm`이 실행되며 `npx.cmd`가 있고 PATH 등록이 모두 있으면 건너뜀. 설치 상태나 버전이 부족하면 설치·업그레이드하고, PATH가 빠졌으면 복구
  - PATH 변경은 이미 열린 프로그램에 반영되지 않음. 새 터미널을 열고, VS Code 같은 터미널 부모 프로그램은 재시작
  - 업데이트: 이 단계를 다시 실행

## diff2html

- Setup: [generic-windows/scripts/setup-diff2html.ps1](../../generic-windows/scripts/setup-diff2html.ps1) (npm `diff2html-cli` 최신 설치. 코드 수정 뒤 폰으로 파일별 색상 diff를 보는 HTML을 만드는 도구로, 사용법은 [tools/diff-html](../../../tools/diff-html/README.md). 전체 Setup에서 Node.js 다음에 실행)
  - 다시 실행 시: `diff2html --version`이 동작하면 건너뜀
  - 텔레메트리: 없음. diff 텍스트를 읽어 로컬 HTML 파일만 만듦
  - 업데이트: `npm i -g diff2html-cli@latest`

## Bitwarden CLI

- Setup: [scripts/setup-bitwarden-cli.ps1](../scripts/setup-bitwarden-cli.ps1) (공식 네이티브 실행 파일(Windows x64 zip)을 `~/.local/bin/bw.exe`에 설치하고, `.env`의 `VAULTWARDEN_URL`을 Vaultwarden 서버로 설정. Node.js는 필요 없음. 전체 Setup에서 Node.js 다음, OpenCode·에이전트 설치보다 먼저 실행)
  - 다시 실행 시: 네이티브 `~/.local/bin/bw.exe`가 있고 사용자 PATH에 `~/.local/bin`이 있으며 `.env`의 `VAULTWARDEN_URL`과 `bw config server` 값이 같으면 건너뜀. 빠진 부분만 복구. `.env`가 없으면 예시에서 만들고, `VAULTWARDEN_URL`이 비어 있거나 예시 값이면 URL을 입력할 때까지 SKIP
  - 설정: `.env`의 `VAULTWARDEN_URL`을 실제 HTTPS 주소로 바꿈. 예시 형식은 [.env.example](../.env.example) 참고. `.env`는 Git에서 무시됨
  - 옛 npm 설치(`%APPDATA%\npm\bw.cmd`)가 사용자 PATH에서 `~/.local/bin`보다 앞에 있으면 네이티브 `bw.exe`를 가리므로 경고만 하고 지우지는 않음. 제거는 `npm uninstall -g @bitwarden/cli`
  - 금고 로그인/잠금 해제는 필요할 때 직접 `bw login` / `bw unlock`으로 진행. 마스터 암호와 세션 키는 설정 파일이나 로그에 저장하지 않음
  - 비밀값 저장 형식: 각 값을 별도 Vaultwarden 항목에 두고, 항목 이름과 사용자 이름은 키 이름으로, 비밀번호 필드는 값으로 설정. 스크립트는 `BW_SESSION` 또는 `tools/bw-session`의 DPAPI 세션을 사용
  - 업데이트: `~/.local/bin/bw.exe`를 지우고 이 단계를 다시 실행

## Bitwarden 데스크톱 앱

- Setup: [scripts/setup-bitwarden.ps1](../scripts/setup-bitwarden.ps1) (공식 설치 파일로 Bitwarden 데스크톱 앱을 사용자 단위로 설치하고, SSH 에이전트 파이프를 두고 충돌하는 Windows OpenSSH Authentication Agent 서비스를 비활성화하며, `.env`의 `VAULTWARDEN_URL`을 앱 서버로 설정. 볼트에 저장한 SSH key 항목을 에이전트로 쓰기 위한 단계이며, 전체 Setup에서 Bitwarden CLI 다음에 실행)
  - 다시 실행 시: 앱이 설치돼 있고 서버가 `VAULTWARDEN_URL`과 같으며 OpenSSH Authentication Agent 서비스가 비활성화 상태면 건너뜀. 빠진 부분만 처리. `.env`가 없으면 예시에서 만들고, `VAULTWARDEN_URL`이 비어 있거나 예시 값이면 URL을 입력할 때까지 서버 설정만 SKIP. 앱이 실행 중이면 설정 파일이 덮어써지므로 앱을 닫고 다시 실행
  - 첫 실행 때 로그인한 뒤, 설정(Settings) > 앱 설정(App settings) > SSH 에이전트 사용(Enable SSH agent)을 직접 켬. 에이전트는 볼트가 풀려 있을 때만 키를 제공
  - 업데이트: 앱 자체 자동 업데이트를 따름


## Go (m11 빌드용)

- 설치: [scripts/setup-go.ps1](../scripts/setup-go.ps1) (Go 1.22 이상 설치. 전체 Setup 단계에는 넣지 않고 m11처럼 Go 기반 도구를 Windows에서 빌드·테스트할 때 직접 실행. 관리자 세션은 go.dev 공식 MSI로 `C:\Program Files\Go`에 시스템 전체 설치하고, 일반 세션은 공식 windows-amd64 zip을 `%LOCALAPPDATA%\Programs\Go`에 풀어 사용자 PATH에만 등록)
  - 다시 실행 시: Go 1.22 이상이 이미 있으면 설치를 건너뛰고 PATH만 점검해 빠진 곳을 보완
  - 업데이트: 새 버전이 필요하면 설치 폴더를 지우고 이 스크립트를 다시 실행
