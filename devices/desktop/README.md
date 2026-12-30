# desktop

- 기본 데스크탑 설정 자동화
- 지원OS: Windows 11


> **목차 안내**: 아래 세부 항목은 원문 손실 없이 **6개 카테고리 `<details>` 접기 박스**로 묶었습니다. 필요한 항목만 펼쳐서 보세요.

| 카테고리 | 포함 예시 |
| --- | --- |
| 1. Windows 기본 설정 · 유틸리티 | hostname, 시간, RDP, Chrome, PowerToys, 자동 로그인 |
| 2. 개발 도구 · 런타임 · 보안 | Git, Python, VS Code, Cursor, Docker, Node.js, Bitwarden |
| 3. 네트워크 · VPN · 원격 제어 | Tailscale, TailRemote, Sunshine, Proton VPN |
| 4. AI 에이전트 · CLI · 공통 규칙 | OpenCode, Kilo, Gemini, Cline, Hermes (CLI·Desktop), Junie, Claude Code, Codex |
| 5. 스킬 · 플러그인 · MCP · 자동화 | Humanizer, Superpowers, Context7/Playwright MCP, OpenCLI |
| 6. 서비스 · 대시보드 · 봇 · API · 알림 | Obsidian, Discord, Aside, PhoneBox, Slack Hermes, Vaaya, Happy, Codyssey, 텔레그램 |

## 기능

- 전체 Setup: PowerShell에서 이 한 줄만 실행 ([setup.ps1](setup.ps1)):

```powershell
irm https://raw.githubusercontent.com/s1len7/silent_sdk/main/devices/desktop/setup.ps1 | iex
```

- 저장소: 실행할 때마다 `~\silent_sdk`에 최신 버전을 받음 (Git이 없으면 먼저 설치, git clone이면 `git pull`, 아니면 새로 clone해서 폴더를 교체하고 `logs`와 `.env`는 유지)
- 실패한 단계가 있어도 나머지 단계는 계속 진행하고, 끝에 단계별 결과(OK/SKIP/FAIL) 요약을 보여줌
- 다시 실행: 같은 명령을 다시 실행하면 이미 설정된 단계는 SKIP하고, 실패했거나 안 된 단계만 다시 진행함 (단계별 확인 기준은 아래 각 기능의 "다시 실행 시" 참고)
- 로그: `~\silent_sdk\logs\desktop-<시각>\` (`setup.log` 전체 실행 기록, `*-install.log` 설치 프로그램 로그). 실패한 단계가 있으면 자동으로, 없으면 전송할지 물어보고 동의하면 로그 묶음(setup.log와 설치 로그, 비밀값 가리기 후 암호화)을 NAS 수신 전용 HTTPS 엔드포인트로 자동 전송해 디버깅에 씀 (공통 모듈 `devices/generic-windows/scripts/setup-log-shipper.ps1`). 전송이 안 되면 사용자 폴더 대기열(최대 10건, 7일)에 남고 다음 실행 때 재전송하며, 로그인 시 재전송 예약 작업은 기본으로 만들지 않음. 화면에 표시되는 접수 코드를 알려 주면 해당 로그를 골라 읽을 수 있음



<details>
<summary><strong>1. Windows 기본 설정 · 유틸리티 (20개 항목)</strong></summary>

### hostname 설정

- Setup: [scripts/setup-hostname.ps1](scripts/setup-hostname.ps1) (새 hostname을 물어봄, 엔터를 누르면 기본값 `silent-desktop`, 적용 후 재부팅)
  - 전체 Setup 맨 처음에 물어보므로 이후 단계는 입력 없이 진행됨
  - hostname 규칙: 1~15자 영문·숫자·하이픈, 숫자만은 안 됨, 하이픈으로 시작·끝나면 안 됨
  - 다시 실행 시: 고른 hostname이 지금 hostname과 같거나, 변경 후 재부팅 대기 중이면 건너뜀


### 시간 동기화

- Setup: [../generic-windows/scripts/setup-time-sync.ps1](../generic-windows/scripts/setup-time-sync.ps1) (Windows 시간 서비스(W32Time)로 인터넷 시간 서버(`time.windows.com`)와 동기화, 즉시 다시 동기화)
  - 다시 실행 시: 서비스가 실행 중이고 자동 시작, NTP 방식, 시간 서버 설정, NTP 클라이언트가 모두 켜져 있고 최근 24시간 안에 동기화 기록이 있으면 건너뜀. 빠진 설정만 복구하고 다시 동기화
  - 관리자 권한 없이 실행하면 현재 상태만 출력하고 건너뜀


### Windows 업데이트

- Setup: [scripts/setup-windows-update.ps1](scripts/setup-windows-update.ps1) (드라이버 포함 모든 업데이트 설치, Windows 내장 업데이트 API 사용)
  - 기능 업데이트(Windows 버전 변경)와 사용자 입력이 필요한 업데이트는 제외
  - 업데이트를 하나씩 받고 설치하며 진행 막대와 `[3/25]` 같은 진행 줄을 보여줌
  - 업데이트 하나가 오래 걸려도 1분마다 `still working ... (경과 시간)` 줄을 남겨 멈추지 않았음을 알 수 있음 (로그에도 기록)
  - 자동으로 재부팅하지 않음. 재부팅이 필요하면 재부팅 후 전체 Setup을 다시 실행해 남은 업데이트 설치
  - 다시 실행 시: 설치할 업데이트가 없거나, 이전 업데이트의 재부팅이 대기 중이면 건너뜀


### 원격 데스크톱 켬

- Setup: [../generic-windows/scripts/setup-rdp.ps1](../generic-windows/scripts/setup-rdp.ps1) (Windows 공통 스크립트, 원격 데스크톱 켬, NLA 사용, 방화벽 3389 허용)
  - 다시 실행 시: 원격 데스크톱 허용, NLA, 방화벽 규칙이 모두 켜져 있으면 건너뜀
  - Windows Home 에디션은 원격 데스크톱 호스트를 지원하지 않아 건너뜀
  - 접속하려면 로그인 계정에 비밀번호가 있어야 함


### 한국어 언어

- Setup: [../generic-windows/scripts/setup-korean-language.ps1](../generic-windows/scripts/setup-korean-language.ps1) (Windows 공통 스크립트, 표시 언어가 한국어가 아니면 한국어 언어팩을 설치해 표시 언어를 한국어로 바꾸고, 입력 언어에 한국어가 없으면 한국어 입력을 추가)
  - Windows 10 20H2 이상과 Windows 11은 Install-Language, 그보다 오래된 Windows 10은 Language.Basic 기능으로 설치. 언어팩 다운로드는 보통 5~15분 걸려 진행 시간을 15초마다 출력
  - 언어팩 설치는 관리자 권한이 있을 때만 적용하고, 없으면 입력만 적용한 뒤 건너뜀. Home Single Language 에디션은 표시 언어를 바꿀 수 없어 입력만 적용
  - 표시 언어 변경은 로그아웃 후 다시 로그인해야 적용됨
  - 다시 실행 시: 표시 언어가 이미 한국어이고 입력 언어에 한국어가 있으면 건너뜀. 하나만 돼 있으면 빠진 부분만 적용


### 바탕화면 아이콘

- Setup: [../generic-windows/scripts/setup-desktop-icons.ps1](../generic-windows/scripts/setup-desktop-icons.ps1) (내 PC, 사용자 폴더, 네트워크, 제어판, 휴지통 아이콘 표시, 현재 사용자)
  - 설정 > 개인 설정 > 테마 > 바탕 화면 아이콘 설정과 같은 값
  - 바탕화면에서 F5(새로 고침)하거나 다시 로그인하면 보임
  - 다시 실행 시: 다섯 아이콘이 모두 표시로 설정돼 있으면 건너뜀


### 탐색기 시작 위치

- Setup: [../generic-windows/scripts/setup-explorer-startup.ps1](../generic-windows/scripts/setup-explorer-startup.ps1) (탐색기 시작 위치를 내 PC/이 PC로 설정. 현재 사용자 HKCU만 변경해 관리자 권한 없이 동작하지만 전체 Setup은 관리자로 실행됨. 적용 후 탐색기 자동 재시작, 열린 탐색기 창은 닫힘)
  - 변경 전 값은 로그에 남기고 백업은 하지 않음
  - 다시 실행 시: `LaunchTo`가 1이면 건너뜀


### 숨김 파일 및 폴더 표시

- Setup: [../generic-windows/scripts/setup-show-hidden-files.ps1](../generic-windows/scripts/setup-show-hidden-files.ps1) (숨김 파일·폴더 표시. 현재 사용자 HKCU만 변경해 관리자 권한 없이 동작하지만 전체 Setup은 관리자로 실행됨. 적용 후 탐색기 자동 재시작, 열린 탐색기 창은 닫힘)
  - 변경 전 값은 로그에 남기고 백업은 하지 않음
  - 다시 실행 시: `HideFileEx`가 0이면 건너뜀


### 알려진 파일 형식 확장명 표시

- Setup: [../generic-windows/scripts/setup-show-file-extensions.ps1](../generic-windows/scripts/setup-show-file-extensions.ps1) (알려진 파일 형식의 확장명 표시. 현재 사용자 HKCU만 변경해 관리자 권한 없이 동작하지만 전체 Setup은 관리자로 실행됨. 적용 후 탐색기 자동 재시작, 열린 탐색기 창은 닫힘)
  - 변경 전 값은 로그에 남기고 백업은 하지 않음
  - 다시 실행 시: `HideFileExt`가 0이면 건너뜀


### 탐색기에서 PowerShell·명령 프롬프트 열기

- Setup: [../generic-windows/scripts/setup-explorer-terminal-here.ps1](../generic-windows/scripts/setup-explorer-terminal-here.ps1) (폴더·폴더 빈 곳·드라이브 오른쪽 버튼 메뉴에 "여기서 PowerShell 열기"와 "여기서 명령 프롬프트 열기" 추가. 윈도우 10·11 모두 동작. 현재 사용자 HKCU만 변경해 관리자 권한 없이 동작하지만 전체 Setup은 관리자로 실행됨. 탐색기를 재시작하지 않음)
  - 다시 실행 시: 두 메뉴 6곳이 모두 등록돼 있으면 건너뜀, 한쪽만 있으면 빠진 쪽만 복구
  - 원복: 아래 명령으로 넣은 키만 제거해 이전 상태로 되돌림

```powershell
& "$HOME\silent_sdk\devices\generic-windows\scripts\setup-explorer-terminal-here.ps1" -Remove
```


### 트레이 아이콘

- Setup: [scripts/setup-tray-icons.ps1](scripts/setup-tray-icons.ps1) (전체 셋업에서는 `-All`로 가능한 모든 트레이 아이콘 표시. 블루투스 아이콘 포함. 단독 실행 시 블루투스, 하드웨어 안전하게 제거, NVIDIA Container만 표시)
  - 다시 실행 시: 이미 표시로 설정돼 있으면 건너뜀

### 기본 오디오 출력 백업·복구

- Setup: [scripts/setup-audio.ps1](scripts/setup-audio.ps1) (OpenUltron 단계가 기본 출력 장치를 바꿔놓지 않게 지킴. 장치 이름을 코드에 박지 않음)
  - OpenUltron 단계 바로 앞(`audio-backup`)에 지금 기본 출력 장치를 적어두고, 바로 뒤(`audio-restore`)에 적어둔 장치로 다시 돌려놓음. 그 단계가 가상 케이블 등을 기본으로 잡아도 끝나면 원래대로 돌아옴
  - 역할 3개(콘솔·멀티미디어·통신)를 각각 백업·복구하고, 복구 뒤 현재 기본 장치를 다시 읽어 확인함
  - 적어둔 장치가 그사이 사라졌거나 꺼져 있으면 그 역할은 건드리지 않고 로그만 남김
  - 시작할 때 이미 잘못 잡힌 상태면 그 상태를 지키는 것이라 고쳐주지는 않음
  - 다시 실행 시: 백업은 매번 새로 적고, 복구는 이미 원래 장치면 건너뜀

### Google Chrome

- Setup: [scripts/setup-chrome.ps1](scripts/setup-chrome.ps1) (엔터프라이즈 64-bit MSI 최신 버전, 무인 설치)
  - 다시 실행 시: Chrome이 설치돼 있으면 건너뜀 (업데이트는 Chrome이 직접 함)
- Setup: [scripts/setup-chrome-extensions.ps1](scripts/setup-chrome-extensions.ps1) (uBlock Origin Lite 광고 차단 + SponsorBlock 협찬 구간 건너뛰기를 정책으로 강제 설치)
  - 다시 실행 시: 이미 등록돼 있으면 건너뜀


### PowerToys

- Setup: [scripts/setup-powertoys.ps1](scripts/setup-powertoys.ps1) (최신 버전)
  - 다시 실행 시: 설치돼 있고 아래 설정이 모두 맞으면 건너뜀. 어긋난 설정만 고침
  - 설치 후 환영 창, 새로운 기능(What's new) 창을 띄우지 않음
  - ZoomIt 활성화 (정책으로 켜서 PowerToys 설정에서 끌 수 없음)
  - 자동 시작 켜고 FancyZones 활성화
  - 3번 모니터(Samsung U32J59x 세로 `2160×3840`) 배율 175%, FancyZones 2행 칸(첫 행 2열·둘째 행 1열, 행·열 비율 50/50, 간격 16) 보장. 모니터 식별값은 실행할 때 장비에서 읽어 공개 저장소에 적지 않음. 배율·비율·간격은 [scripts/powertoys.json](scripts/powertoys.json)에서 바꿈

<!--
### ZoomIt

- Setup: [scripts/setup-zoomit.ps1](scripts/setup-zoomit.ps1) (Program Files 설치, 시작 메뉴 바로가기)
  - 다시 실행 시: 프로그램과 시작 메뉴 바로가기가 있으면 건너뜀
 -->

### WinGet

- Setup: [../generic-windows/scripts/setup-winget.ps1](../generic-windows/scripts/setup-winget.ps1) (Windows 공통 스크립트, winget이 없거나 실행되지 않을 때 설치, LTSC/IoT처럼 Microsoft Store가 없는 환경용)
  - winget GitHub 릴리스의 설치 파일, 의존 패키지, 라이선스 파일로 PC 전체에 등록 (`Add-AppxProvisionedPackage -LicensePath`) 후 현재 사용자에 바로 연결
  - 라이선스 없이 설치하면 "관련 앱 라이선스를 찾을 수 없습니다" 오류로 winget이 실행되지 않음
  - 다시 실행 시: `winget --version`이 실행되면 건너뜀


### Mozilla Firefox

- Setup: [scripts/setup-firefox.ps1](scripts/setup-firefox.ps1) (winget `Mozilla.Firefox` 최신 버전 무인 설치. muse-cli가 Firefox 프로필의 muse.ai 로그인을 읽는 용도)
  - 다시 실행 시: Firefox가 설치돼 있고 아래 정책이 적용돼 있으면 건너뜀. 설치만 돼 있으면 정책만 적용 (업데이트는 Firefox가 직접 함)
- 텔레메트리·광고: 설치 폴더 `distribution\policies.json` 정책으로 텔레메트리·스터디·기본 브라우저 에이전트·홈 화면 스폰서 콘텐츠를 끔
- 기본 브라우저는 바꾸지 않음. 처음 한 번 Firefox에서 muse.ai에 로그인한 뒤 `muse-cli auth export --browser firefox` 실행

### Microsoft PC Manager

- Setup: [scripts/setup-pcmanager.ps1](scripts/setup-pcmanager.ps1) (winget으로 Store 앱 설치, winget은 위 WinGet 단계에서 준비)
  - 다시 실행 시: winget 목록에 PC Manager가 있으면 건너뜀. Windows 11과 Store가 없는 LTSC·IoT 에디션에서는 설치하지 않고 건너뜀


### Microsoft Solitaire Collection 제거

- Setup: [scripts/setup-remove-solitaire.ps1](scripts/setup-remove-solitaire.ps1) (설치된 앱과 프로비저닝 패키지를 모두 제거, unattend.xml의 첫 로그인 제거가 먹지 않을 때를 대비)
  - 다시 실행 시: Solitaire가 설치돼 있지 않으면 건너뜀


### Microsoft Copilot 제거

- Setup: [scripts/setup-remove-copilot.ps1](scripts/setup-remove-copilot.ps1) (Windows 10·11의 `Microsoft.Copilot` 앱과 프로비저닝 패키지를 모든 사용자에서 제거하고, 현재 사용자의 작업표시줄 Copilot 버튼(`ShowCopilotButton=0`)과 레거시 Windows Copilot(`TurnOffWindowsCopilot=1`)을 끔. Windows 11 unattend.xml의 첫 로그인 제거가 먹지 않을 때를 대비)
  - 다시 실행 시: `Microsoft.Copilot` 앱·프로비저닝 패키지가 없고 두 값이 모두 적용돼 있으면 건너뜀. 빠진 부분만 처리
  - Windows 11에서는 새 Copilot 앱을 패키지로 제거하고, `TurnOffWindowsCopilot`은 옛 통합 Copilot에만 적용됨 (Microsoft가 사용 중단 예고). Win11 24H2 이상에서는 새 앱에 듣지 않을 수 있음
  - 앱 제거는 설치된 사용자 전체에 적용되지만 버튼·정책 값은 현재 사용자(HKCU)에만 적용됨. 다시 로그인하거나 탐색기를 다시 시작해야 반영될 수 있음
  - Microsoft 365 Copilot과 Edge Copilot은 제거하지 않음. 업데이트나 Store로 다시 설치될 수 있으며 AppLocker 차단은 하지 않음


### Microsoft Bing 제거

- Setup: [scripts/setup-remove-bing.ps1](scripts/setup-remove-bing.ps1) (Windows 10·11의 `Microsoft.BingSearch` 앱과 프로비저닝 패키지를 모든 사용자에서 제거. Windows 11 unattend.xml의 첫 로그인 제거가 먹지 않을 때를 대비)
  - 다시 실행 시: `Microsoft.BingSearch` 앱과 프로비저닝 패키지가 모두 없으면 건너뜀
  - Windows Search의 Bing 웹 검색 공급자 앱이라 제거하면 시작 메뉴·작업 표시줄 검색의 Bing 웹 결과가 빠짐 (로컬 검색은 유지)
  - 업데이트나 Store로 다시 설치될 수 있으며 AppLocker 차단은 하지 않음


### Sysinternals Suite

- Setup: [scripts/setup-sysinternals.ps1](scripts/setup-sysinternals.ps1) (Program Files 설치, PATH 추가, EULA 자동 동의)
  - 다시 실행 시: 설치 폴더, PATH, EULA 동의가 모두 돼 있으면 건너뜀


### 자동 로그인

- Setup: [generic-windows/scripts/setup-autologon.ps1](../generic-windows/scripts/setup-autologon.ps1) (공통 모듈. 현재 로그인한 계정, Sysinternals Autologon 사용, 다음 부팅부터 적용)
  - 다시 실행 시: 자동 로그인이 현재 계정으로 켜져 있으면 건너뜀
  - 실행 중 계정 비밀번호를 물음. 비밀번호가 맞는지 확인한 뒤 설정하고, 빈 값으로 Enter를 누르거나 입력할 수 없는 환경이면 건너뜀
  - 비밀번호는 레지스트리 평문이 아니라 암호화된 LSA secret으로 저장됨 (관리자는 복호화할 수 있음)
  - 로컬 계정만 지원 (Microsoft 계정, 도메인 계정은 건너뜀)
  - 부팅할 때 Shift를 누르고 있으면 한 번 건너뛸 수 있음. 끄려면 `Autologon64.exe`를 실행해 Disable





</details>

<details>
<summary><strong>2. 개발 도구 · 런타임 · 보안 (10개 항목)</strong></summary>

### Git

- Setup: [../generic-windows/scripts/setup-git.ps1](../generic-windows/scripts/setup-git.ps1) (Windows 공통 스크립트, `-Edition Full`로 Git Bash 포함 정식판 최신 64-bit를 per-user 무인 설치. Claude Code 등 에이전트 훅이 Git Bash를 요구하므로 desktop은 MinGit이 아니라 정식판)
  - 다시 실행 시: 정식판 Git이 설치돼 있고 아래 전역 설정이 모두 같으면 건너뜀. MinGit만 있으면 건너뛰지 않고 정식판으로 교체함. 설치만 돼 있으면 빠진 설정만 적용
  - 전역 설정: `user.name`, `user.email`(GitHub noreply 주소로 비식별화), `init.defaultBranch=main`(새 저장소 첫 브랜치), `fetch.prune=true`(원격에서 지운 브랜치 정리), `pull.rebase=true` · `rebase.autoStash=true`(pull 시 직선 이력 유지 · 미커밋 수정 자동 보관/복원)


### GitHub CLI

- Setup: [scripts/setup-github-cli.ps1](scripts/setup-github-cli.ps1) (winget `GitHub.cli`로 GitHub CLI(`gh`) 설치. 로그인이 장비에 자격 증명을 남기므로 빌린 PC용 generic-windows가 아니라 desktop에만 둠. 이슈·PR·Actions를 터미널에서 다루며, 에이전트도 같은 `gh`를 씀)
  - 다시 실행 시: `gh`가 설치돼 있고 텔레메트리가 꺼져 있으면 건너뜀. 텔레메트리만 켜져 있으면 그 설정만 복구
  - 텔레메트리: 기본 켜짐이라 `gh config set telemetry disabled`로 끔
  - 로그인: 첫 실행 때 대화형 터미널에서 `gh auth login` 1회. 로그인 전에는 공개 데이터만 조회 가능


### Python

- Setup: [scripts/setup-python.ps1](scripts/setup-python.ps1) (현재 사용자용, `%LOCALAPPDATA%\Programs\Python\Python312`에 설치)
  - 다시 실행 시: Python 3.12와 모든 패키지가 설치돼 있으면 건너뜀. 패키지만 빠져 있으면 패키지만 설치
  - 버전: 가장 많이 쓰는 3.12 ([pypistats](https://pypistats.org/packages/pandas) 기준) 중 Windows 설치 파일이 있는 최신 패치 (3.12.10)
    - 3.12는 보안 수정만 받는 단계라 3.12.11 이후는 Windows 설치 파일이 없음. 버전은 스크립트의 `$minor`로 변경
  - PATH 환경변수에 추가하지 않음. `py -3.12`로 실행 (py 런처는 함께 설치됨)
  - 설치 후 tqdm, pandas, matplotlib, seaborn, scikit-learn, ipykernel, openpyxl, requests 설치


### Visual Studio Code

- Setup: [../generic-windows/scripts/setup-vscode.ps1](../generic-windows/scripts/setup-vscode.ps1) (Windows 공통 스크립트, System Installer x64 최신 버전, PATH 추가, 탐색기 "Code로 열기" 메뉴)
  - 다시 실행 시: VS Code가 설치돼 있으면(PC 전체 또는 사용자 단위) 건너뜀
- 텔레메트리: 사용자 설정의 `telemetry.telemetryLevel = off`로 끔 (위 설정 단계)
- Setup: [../generic-windows/scripts/setup-vscode-extensions.ps1](../generic-windows/scripts/setup-vscode-extensions.ps1) (Windows 공통 스크립트, 현재 사용자에 확정 목록 44개 확장 설치: 에이전트·Python·Jupyter·C/C++·원격·Docker 등)
  - 다시 실행 시: 44개 확장이 모두 설치돼 있으면 건너뜀. 빠진 확장만 설치
- Setup: [../generic-windows/scripts/setup-vscode-settings.ps1](../generic-windows/scripts/setup-vscode-settings.ps1) (Windows 공통 스크립트, 사용자 설정 `%APPDATA%\Code\User\settings.json`에 `telemetry.telemetryLevel: "off"`(사용 데이터 전송 끄기)를 넣음, 다른 설정·주석은 그대로 둠)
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


### 작업표시줄 고정

- Setup: [scripts/setup-taskbar-pins.ps1](scripts/setup-taskbar-pins.ps1) (기존 고정 유지, 뒤에 Chrome, VS Code, PuTTY, 캡처도구 고정)
  - 다시 실행 시: 정책을 다시 적용함. Home 에디션에서는 정책이 적용되지 않아 건너뜀

### 최적화 (광고·위젯 끄기)

- Setup: [../generic-windows/scripts/setup-optimization.ps1](../generic-windows/scripts/setup-optimization.ps1) (Windows 공통 스크립트, 잠금화면 위젯·팁, 시작·설정 광고와 제안, 자동 설치 제안 앱, 뉴스 피드, 검색창 웹 검색, Copilot, 광고 ID, Game DVR, 투명 효과를 끔)
  - 다시 실행 시: 설정이 모두 적용돼 있으면 건너뜀

<!--
### Cursor

- 전체 셋업에서 비활성화됨. 설치 오류로 단계가 주석 처리돼 있음

- Setup: [scripts/setup-cursor.ps1](scripts/setup-cursor.ps1) (공식 Windows x64 사용자 범위 설치 파일을 `%LOCALAPPDATA%\Programs\cursor`에 무인 설치)
  - 다시 실행 시: `%LOCALAPPDATA%\Programs\cursor\Cursor.exe`가 있으면 건너뜀 (Cursor가 스스로 업데이트)
- 텔레메트리: 사용자 설정의 `telemetry.telemetryLevel = off`로 끔 (위 설정 단계)
  - 최신 버전은 https://cursor.com/download 페이지의 다운로드 링크에서 읽음 (예: `3.27` → 3.27.22). 페이지 구조가 바뀌어 링크를 못 찾으면 FAIL
  - 설치 프로그램은 Inno Setup이라 `/VERYSILENT /LOG`로 무인 설치하고 로그를 `cursor-install.log`에 남김
- Setup: [scripts/setup-cursor-extensions.ps1](scripts/setup-cursor-extensions.ps1) (현재 사용자에 확장 설치: Python `ms-python.python`, Microsoft 인증 게시자)
  - 다시 실행 시: 확장이 모두 설치돼 있으면 건너뜀. 빠진 확장만 설치
  - Remote - SSH·Remote Explorer는 넣지 않음: Cursor는 자체 원격 기능을 쓰므로 VS Code 원격 확장이 동작하는지 확인하지 못함
- Setup: [scripts/setup-cursor-settings.ps1](scripts/setup-cursor-settings.ps1) (사용자 설정 `%APPDATA%\Cursor\User\settings.json`에 `telemetry.telemetryLevel: "off"`를 넣음, 다른 설정·주석은 그대로 둠)
  - 다시 실행 시: 값이 이미 `"off"`이면 건너뜀. 다른 값이면 그 값만 바꿈
  - 첫 실행 때 VS Code 설정을 가져오는 화면이 뜨면 넣어 둔 값이 덮어써질 수 있음. 그 경우 이 단계를 다시 실행
-->

### Docker + Docker Desktop

- Setup: [scripts/setup-docker.ps1](scripts/setup-docker.ps1) (WSL 2 활성화 후 Docker Desktop 최신 버전 설치, docker-users 그룹 추가, 적용 후 재부팅)
  - 다시 실행 시: Docker Desktop이 설치돼 있고 사용자가 docker-users 그룹에 있으면 건너뜀. 그룹만 빠져 있으면 그룹만 추가
  - Docker Engine, CLI, Compose는 Docker Desktop에 포함


### Node.js

- Setup: [generic-windows/scripts/setup-nodejs.ps1](../generic-windows/scripts/setup-nodejs.ps1) (관리자 권한 세션이면 nodejs.org 공식 MSI로 시스템 전체 설치, 아니면 공식 win-x64 zip을 `%LOCALAPPDATA%\Programs\nodejs`에 설치하고 사용자 PATH에 등록. 전체 Setup에서 Docker 다음, OpenCode보다 먼저 실행)
  - 다시 실행 시: Node.js 22 이상이고 `npm`이 실행되며 `npx.cmd`가 있고 PATH 등록이 모두 있으면 건너뜀. 설치 상태나 버전이 부족하면 설치·업그레이드하고, PATH가 빠졌으면 복구
  - PATH 변경은 이미 열린 프로그램에 반영되지 않음. 새 터미널을 열고, VS Code 같은 터미널 부모 프로그램은 재시작
  - 업데이트: 이 단계를 다시 실행

### diff2html

- Setup: [generic-windows/scripts/setup-diff2html.ps1](../generic-windows/scripts/setup-diff2html.ps1) (npm `diff2html-cli` 최신 설치. 코드 수정 뒤 폰으로 파일별 색상 diff를 보는 HTML을 만드는 도구로, 사용법은 [tools/diff-html](../../tools/diff-html/README.md). 전체 Setup에서 Node.js 다음에 실행)
  - 다시 실행 시: `diff2html --version`이 동작하면 건너뜀
  - 텔레메트리: 없음. diff 텍스트를 읽어 로컬 HTML 파일만 만듦
  - 업데이트: `npm i -g diff2html-cli@latest`

### scrcpy

- Setup: [generic-windows/scripts/setup-scrcpy.ps1](../generic-windows/scripts/setup-scrcpy.ps1) (winget `Genymobile.scrcpy`와 `Google.PlatformTools`(adb) 설치. 안드로이드 폰 화면을 desktop 창에 띄워 마우스·키보드로 제어. 전체 Setup에서 Sysinternals 다음에 실행)
  - 다시 실행 시: `scrcpy --version`과 `adb --version`이 모두 동작하면 건너뜀. 빠진 쪽만 설치
  - 텔레메트리: 없음. 연결한 폰하고만 통신
  - 업데이트: `winget upgrade --id Genymobile.scrcpy -e`와 `winget upgrade --id Google.PlatformTools -e`
  - 장비 연결: `tools\silent-tray\scrcpy\connect-scrcpy.ps1` 실행. 폰 무선 디버깅을 켜고 같은 Wi-Fi에 두면 찾아서 연결하고 창을 띄움. 처음 한 번만 폰의 페어링 코드 입력이 필요하고 이후에는 코드 없이 연결됨. 특정 폰만 열려면 `-Serial <시리얼에 포함된 글자> -Name <창 제목>` 지정 (시리얼에 그 글자가 포함된 폰이 전부 열리므로 겹치지 않을 만큼만 적으면 됨). 충전 중에는 화면이 꺼지지 않게 유지(`--stay-awake`)해 화면 꺼짐으로 무선 연결이 끊기는 것을 막음. 마우스 오른쪽 클릭은 뒤로 가기, 가운데 클릭은 홈

### Bitwarden CLI

- Setup: [scripts/setup-bitwarden-cli.ps1](scripts/setup-bitwarden-cli.ps1) (공식 네이티브 실행 파일(Windows x64 zip)을 `~/.local/bin/bw.exe`에 설치하고, `.env`의 `VAULTWARDEN_URL`을 Vaultwarden 서버로 설정. Node.js는 필요 없음. 전체 Setup에서 Node.js 다음, OpenCode·에이전트 설치보다 먼저 실행)
  - 다시 실행 시: 네이티브 `~/.local/bin/bw.exe`가 있고 사용자 PATH에 `~/.local/bin`이 있으며 `.env`의 `VAULTWARDEN_URL`과 `bw config server` 값이 같으면 건너뜀. 빠진 부분만 복구. `.env`가 없으면 예시에서 만들고, `VAULTWARDEN_URL`이 비어 있거나 예시 값이면 URL을 입력할 때까지 SKIP
  - 설정: `.env`의 `VAULTWARDEN_URL`을 실제 HTTPS 주소로 바꿈. 예시 형식은 [.env.example](.env.example) 참고. `.env`는 Git에서 무시됨
  - 옛 npm 설치(`%APPDATA%\npm\bw.cmd`)가 사용자 PATH에서 `~/.local/bin`보다 앞에 있으면 네이티브 `bw.exe`를 가리므로 경고만 하고 지우지는 않음. 제거는 `npm uninstall -g @bitwarden/cli`
  - 금고 로그인/잠금 해제는 필요할 때 직접 `bw login` / `bw unlock`으로 진행. 마스터 암호와 세션 키는 설정 파일이나 로그에 저장하지 않음
  - 비밀값 저장 형식: 각 값을 별도 Vaultwarden 항목에 두고, 항목 이름과 사용자 이름은 키 이름으로, 비밀번호 필드는 값으로 설정. 스크립트는 `BW_SESSION` 또는 `tools/bw-session`의 DPAPI 세션을 사용
  - 업데이트: `~/.local/bin/bw.exe`를 지우고 이 단계를 다시 실행

### Bitwarden 데스크톱 앱

- Setup: [scripts/setup-bitwarden.ps1](scripts/setup-bitwarden.ps1) (공식 설치 파일로 Bitwarden 데스크톱 앱을 사용자 단위로 설치하고, SSH 에이전트 파이프를 두고 충돌하는 Windows OpenSSH Authentication Agent 서비스를 비활성화하며, `.env`의 `VAULTWARDEN_URL`을 앱 서버로 설정. 볼트에 저장한 SSH key 항목을 에이전트로 쓰기 위한 단계이며, 전체 Setup에서 Bitwarden CLI 다음에 실행)
  - 다시 실행 시: 앱이 설치돼 있고 서버가 `VAULTWARDEN_URL`과 같으며 OpenSSH Authentication Agent 서비스가 비활성화 상태면 건너뜀. 빠진 부분만 처리. `.env`가 없으면 예시에서 만들고, `VAULTWARDEN_URL`이 비어 있거나 예시 값이면 URL을 입력할 때까지 서버 설정만 SKIP. 앱이 실행 중이면 설정 파일이 덮어써지므로 앱을 닫고 다시 실행
  - 첫 실행 때 로그인한 뒤, 설정(Settings) > 앱 설정(App settings) > SSH 에이전트 사용(Enable SSH agent)을 직접 켬. 에이전트는 볼트가 풀려 있을 때만 키를 제공
  - 업데이트: 앱 자체 자동 업데이트를 따름

</details>

<details>
<summary><strong>3. 네트워크 · VPN · 원격 제어 (4개 항목)</strong></summary>

### Tailscale

- Setup: [scripts/setup-tailscale.ps1](scripts/setup-tailscale.ps1) (Tailscale 앱이 설치돼 있지 않으면 winget으로 설치하고, `VAULTWARDEN_URL`이 채워진 `.env`의 Vaultwarden `Tailscale Auth Key` 항목에서 일회용 인증 키를 읽어 연결)
  - 다시 실행 시: Tailscale이 이미 연결돼 있으면 건너뜀. 앱이 미설치거나 터미널이 상호작용 환경이 아니면 건너뜀
- 키 준비: Vaultwarden에 `Tailscale Auth Key`라는 항목을 만들고 password 필드에 짧은 만료의 일회용 Tailscale 인증 키를 저장. 사용된 키는 자동 무효화되므로 다시 인증할 때 새 키로 교체
- 키는 `.env`에 복사하지 않으며, 연결 중 권한 제한 임시 파일로만 전달하고 삭제
- 대화형 터미널이 필요해 비대화형 실행은 건너뜀


### TailRemote (원격 데스크톱)

- Setup: [../generic-windows/scripts/setup-tailremote.ps1](../generic-windows/scripts/setup-tailremote.ps1) (Windows 공통 스크립트, samsung-550xda도 사용. GitHub releases 최신 설치 파일을 SHA-256과 코드 서명 확인 후 설치, Tailscale Serve HTTPS 7443과 내부망 Direct Network 7444를 모두 켬. 설치 프로그램이 만든 전체 허용 방화벽 규칙을 LocalSubnet과 tailnet 범위로 좁힘. 잠금 화면·UAC에서도 키 입력이 되도록 Remote Unlock 보조 서비스를 켬)
  - 다시 실행 시: 설치돼 있고 호스트가 Ready이고 Direct Network가 켜져 있고 방화벽 규칙이 좁혀져 있고 자동 시작이 등록돼 있고 Remote Unlock 서비스가 실행 중이면 건너뜀. 일부만 있으면 빠진 부분만 처리
- 접속: Tailscale 주소는 `tailremote status`의 URL, 내부망 주소는 TailRemote 창에 표시되는 암호 포함 공유 URL 사용. 공유 URL은 다른 사람에게 주지 않음
- 호스트는 화면 캡처를 위해 로그인 세션에서 실행돼야 함. 세션 0에서 뜬 인스턴스는 모듈이 로그인 세션에서 다시 띄움


### Sunshine (폰 확장 모니터)

- Setup: [scripts/setup-sunshine.ps1](scripts/setup-sunshine.ps1) ([Sunshine](https://github.com/SunshineStream/Sunshine) 공식 GitHub 릴리스 MSI와 Virtual Display Driver를 SHA-256 확인 후 설치. 가상 모니터를 `354×768` 세로 확장 화면으로 맞추고, Sunshine 캡처 대상을 가상 모니터로 고정하며, `stream_audio = disabled`로 소리는 PC에서만 나게 하고, 배경 업데이트 확인을 끄고, 방화벽 규칙을 LocalSubnet과 tailnet 범위로 좁히고)
  - 다시 실행 시: Sunshine 실행 파일·서비스 자동 시작, 가상 모니터 장치·저해상도 모드(`1280×720`, `960×540`, `768×432`, `640×360`, `640×480`, `320×240`, `520×240`, `768×354`)·`354×768` 세로 모드, 캡처 대상·소리 끄기·업데이트 확인 끄기 설정, 방화벽 범위, 관리 포트 47990 수신이 모두 있으면 건너뜀. 일부만 있으면 빠진 부분만 처리
- 이미 설치된 Sunshine은 업데이트하지 않고 설정만 보장함
- 관리자 계정 생성과 폰 페어링은 `https://localhost:47990`에서 사용자가 함. 계정과 페어링 정보는 저장소에 넣지 않음
- 폰 쪽은 [Artemis](https://github.com/ClassicOldSong/moonlight-android)에서 Auto Orientation과 Auto Invert Resolution을 켜고 해상도 `768×354`으로 세로 연결하면 `354×768` 화면이 됨


#### Chrome 모바일 페이지

- Setup: [scripts/setup-sunshine-chrome-mobile.ps1](scripts/setup-sunshine-chrome-mobile.ps1) (전용 프로필 `%LOCALAPPDATA%\ChromeMobileSunshine`와 바탕화면 `Chrome-Mobile-Sunshine` 바로가기를 만들고, 실행 옵션으로 Android 폰 user agent를 고정하며 창 크기를 `480×640`로 맞춤. 기존 Chrome 프로필은 건드리지 않음)
  - 다시 실행 시: 전용 프로필 폴더가 있고 바로가기 대상·인자·작업 폴더가 모두 같으면 건너뜀. 일부만 있으면 빠진 부분만 다시 만듦. Chrome이 없으면 실패로 보고함
- 실행: desktop 바탕화면 `Chrome-Mobile-Sunshine` 바로가기로 실행. 프로필 폴더만 먼저 만들고, Chrome 프로필 초기화는 첫 실행 때 됨
- 한계: user agent 문자열만 모바일로 바뀜. Client Hints를 보는 사이트는 데스크톱 페이지를 줄 수 있음


### Proton VPN

- Setup: [scripts/setup-proton-vpn.ps1](scripts/setup-proton-vpn.ps1) (공식 릴리스 노트에서 현재 안정 버전을 읽어 공식 배포 서버의 설치 파일을 코드 서명 확인 후 설치. 설치만 하고 계정 가입·로그인·연결은 사용자가 함)
  - 다시 실행 시: 앱과 `ProtonVPN Service`가 모두 있으면 건너뜀. 서비스만 없으면 설치 파일을 다시 실행해 복구. 관리자 권한이 없으면 사유를 찍고 건너뜀
  - 자동 실행 제거: 로그인 시 저절로 켜져 연결되지 않도록 HKCU Run의 `Proton VPN` 항목을 매 실행마다 제거함(설치 직후와 이미 설치된 경우 모두). 연결은 사용자가 직접 함
- 무료 플랜은 데이터 무제한, 기기 1대, 10개국 중 자동 연결. 집 회선에서 막힌 사이트에 접속할 때 사용



</details>

<details>
<summary><strong>4. AI 에이전트 · CLI · 공통 규칙 (20개 항목)</strong></summary>

### OpenCode

- Setup: [../generic-windows/scripts/setup-opencode.ps1](../generic-windows/scripts/setup-opencode.ps1) (Windows 공통 스크립트, 공식 독립 실행 파일 zip으로 OpenCode v2를 `~/.opencode/bin`에 설치, 기본 모델 `opencode/deepseek-v4.1-flash-free`, 실패 시 `opencode-runtime-fallback` 플러그인으로 `opencode/mimo-v2.6-flash-free` → `opencode/nemotron-3.5-super-vl-free` 순으로 전환. Node.js 불필요)
  - 다시 실행 시: v2 실행 파일과 PATH 등록이 있고, `~\.config\opencode\opencode.json`의 기본 모델과 플러그인, `~\.config\opencode\opencode-fallback.json`의 대체 모델이 모두 같고, Vaultwarden에 `GEMINI_API_KEY`가 있으면 사용자 환경 변수 값도 같을 때 건너뜀. 항목이 없으면 Gemini 키 확인은 건너뜀
- 텔레메트리: CLI에 제품 텔레메트리가 없어 끌 것이 없음. 세션 공유(`/share`)는 직접 실행할 때만 동작
- 설정: Vaultwarden 항목 `GEMINI_API_KEY` (Bitwarden CLI나 잠금 해제된 세션이 없거나 항목이 비어 있으면 경고 후 Gemini 연결만 생략하고 무료 모델은 계속 설정), `opencode run -m google/gemini-3.6-flash "..."`로 사용 (`gemini-3.8-flash`는 첫 응답까지 1~3분 걸려 대체 모델 플러그인의 30초 제한에 중단됨)
- 무료 `opencode/` 모델은 로그인 없이 사용 가능
- 설정 파일의 다른 항목은 그대로 둠
- 업데이트: 모듈 재실행 시 v2가 이미 있으면 건너뜀. 최신으로 올리려면 `~/.opencode/bin/opencode.exe`를 지우고 모듈 재실행


### Kilo CLI

- Setup: [generic-windows/scripts/setup-kilo-cli.ps1](../generic-windows/scripts/setup-kilo-cli.ps1) ([Kilo Code CLI](https://kilo.ai/docs/code-with-ai/platforms/cli)를 npm `@kilocode/cli` 최신으로 설치. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `kilo` 명령이 있으면 건너뜀
- 텔레메트리: 제품 텔레메트리가 기본 켜짐. `~/.config/kilo/kilo.jsonc`의 `experimental.openTelemetry = false`로 끔 (파일을 고칠 수 없으면 사용자 환경 변수 `KILO_TELEMETRY_LEVEL=off`)
- 로그인·API 키는 설정하지 않음. 첫 실행에서 `/connect`로 계정 또는 모델 제공자를 연결
- 업데이트: `npm i -g --allow-scripts=@kilocode/cli @kilocode/cli@latest`


<!--
### Copilot CLI

- Setup: [generic-windows/scripts/setup-copilot-cli.ps1](../generic-windows/scripts/setup-copilot-cli.ps1) ([GitHub Copilot CLI](https://github.com/features/copilot/)를 winget `GitHub.Copilot`으로 설치. PowerShell 7이 없으면 함께 설치)
  - 다시 실행 시: Copilot CLI와 PowerShell 7이 있으면 건너뜀
- 텔레메트리: `COPILOT_TELEMETRY_DISABLED=true` 사용자 환경 변수로 끔. 학습 옵트아웃은 [Copilot 설정](https://github.com/settings/copilot/features)에서 직접 끌 것
- 로그인: 첫 실행 때 대화형 터미널에서 `copilot` 실행 후 `/login`. SSH 세션은 자격 증명 저장소를 읽지 못해 헤드리스 실행이 안 됨
- 업데이트: `winget upgrade --id GitHub.Copilot -e`


### Gemini CLI

- Setup: [scripts/setup-gemini-cli.ps1](scripts/setup-gemini-cli.ps1) ([Gemini CLI](https://github.com/google-gemini/gemini-cli)를 npm `@google/gemini-cli` 최신으로 설치. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `gemini` 명령이 있으면 건너뜀
- 텔레메트리: 익명 사용 통계가 기본 켜짐. `~/.gemini/settings.json`의 `privacy.usageStatisticsEnabled = false`로 끔
- 로그인·API 키는 설정하지 않음. 첫 실행에서 Google 계정으로 로그인하거나 API 키를 설정
- 업데이트: `npm i -g --allow-scripts=@google/gemini-cli @google/gemini-cli@latest`
-->

### Cline CLI

- Setup: [scripts/setup-cline-cli.ps1](scripts/setup-cline-cli.ps1) ([Cline](https://cline.bot)을 npm `cline` 최신으로 설치. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `cline` 명령이 있으면 건너뜀
  - 기본 모델: 로그인된 경우 `cline-free/nemotron-3.5-super-vl`(무료), 1일 넘은 허브 데몬은 종료
- 텔레메트리: 오류·사용 보고가 기본 켜짐. `~/.cline/data/settings/global-settings.json`의 `telemetryOptOut = true`로 끔 (적용하려면 Cline 재시작)
- 로그인·API 키는 설정하지 않음. 첫 실행에서 모델 제공자를 연결
- 업데이트: `npm i -g --allow-scripts=cline cline@latest`


### Antigravity CLI

- Setup: [scripts/setup-antigravity-cli.ps1](scripts/setup-antigravity-cli.ps1) ([Antigravity CLI](https://antigravity.google/docs/getting-started/) `agy`를 공식 설치 스크립트로 최신 설치. `%LOCALAPPDATA%\agy\bin`을 사용자 PATH에 추가)
  - 다시 실행 시: `agy` 명령이 있으면 건너뜀
- 텔레메트리: 개인 계정은 Enable Telemetry가 기본 켜짐. `~/.gemini/antigravity-cli/settings.json`의 `enableTelemetry = false`로 로컬 설정을 끔. 계정 쪽 선택이 우선할 수 있어 `/config`에서도 확인
- 로그인·API 키는 설정하지 않음. 첫 실행에서 Google 계정으로 로그인
- 업데이트: 백그라운드에서 자체 업데이트 (`AGY_CLI_DISABLE_AUTO_UPDATE=true`로 끌 수 있음)


### Freebuff CLI

- Setup: [scripts/setup-freebuff-cli.ps1](scripts/setup-freebuff-cli.ps1) ([Freebuff](https://freebuff.com)를 npm `freebuff` 최신으로 설치. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `freebuff` 명령이 있으면 건너뜀
- 텔레메트리: 프롬프트·사용 데이터·광고 신호를 수집하고 공식 opt-out 설정이 없어 끌 수 없음
- 로그인·API 키는 설정하지 않음. 첫 실행 전에 `freebuff login`으로 로그인하고, 프로젝트 폴더에서 `freebuff` 실행
- 모델 사용량까지 무료이고 텍스트 광고로 비용을 충당함. 프롬프트가 광고 분석에 쓰일 수 있음
- 업데이트: `npm i -g freebuff@latest`


### Junie CLI

- Setup: [scripts/setup-junie-cli.ps1](scripts/setup-junie-cli.ps1) ([Junie CLI](https://junie.jetbrains.com/)를 공식 설치 스크립트로 `%USERPROFILE%\.local\bin`에 설치하고 사용자 PATH에 추가)
  - 다시 실행 시: `junie` 명령과 사용자 PATH가 있으면 건너뜀. PATH만 빠졌으면 그 부분만 고침
- 텔레메트리: 익명 통계 공유를 `~/.junie/settings.json`의 `shareAnonymousStatistics = "false"`와 사용자 환경 변수 `JUNIE_SHARE_ANONYMOUS_STATISTICS=false`로 끔. 비영리 라이선스의 상세 데이터 수집은 별도 JetBrains 계정·IDE 설정(Settings > Data Sharing)이라 CLI로 끌 수 없음
- 계정은 설정하지 않음. 첫 실행 때 JetBrains 계정 또는 Junie API 키로 로그인하고, 프로젝트 폴더에서 `junie` 실행. 무료 Lite도 로그인 필요
- 업데이트: `junie update`


### Kiro CLI

- Setup: [scripts/setup-kiro-cli.ps1](scripts/setup-kiro-cli.ps1) ([Kiro CLI](https://kiro.dev/docs/cli/setup/)를 공식 설치 스크립트로 `%LOCALAPPDATA%\Kiro-Cli`에 설치하고 시스템 PATH에 추가)
  - 다시 실행 시: `kiro-cli` 명령이 있으면 건너뜀
- 텔레메트리: 무료·개인 계정은 텔레메트리와 콘텐츠 공유가 기본 켜짐. `kiro-cli settings telemetry.enabled false`와 `kiro-cli settings codeWhisperer.shareCodeWhispererContentWithAWS false`로 끔
- 로그인·API 키는 설정하지 않음. 첫 실행 때 `kiro-cli login`으로 로그인하고, 프로젝트 폴더에서 `kiro-cli` 실행. 무료 월 50크레딧
- 업데이트: 이 단계를 다시 실행


### Devin CLI

- Setup: [scripts/setup-devin-cli.ps1](scripts/setup-devin-cli.ps1) ([Devin CLI](https://docs.devin.ai/cli)를 공식 설치 스크립트로 `%LOCALAPPDATA%\devin\cli\bin`에 설치하고 사용자 PATH에 추가)
  - 다시 실행 시: `devin` 명령이 실제로 실행되고 사용자 PATH에 설치 폴더가 있으면 건너뜀. PATH만 빠졌으면 그 부분만 고침. 텔레메트리 설정과 공통 규칙은 건너뛸 때도 검사해 빠진 것만 복구
- 텔레메트리: OpenTelemetry 내보내기는 기본 꺼짐(사용자 설정에 수집기 주소를 넣어야 켜짐)이고, `%APPDATA%\devin\config.json`의 `otel.enabled = false`와 프롬프트·도구 내용 기록 끄기(`otel.disable_user_prompt_logging`, `otel.disable_tool_logging`)로 고정해 나중에 주소가 들어가도 프롬프트가 나가지 않게 함. 환경 변수만으로는 내보내기가 켜지지 않음. 그 밖의 사용 통계 옵트아웃은 공식 문서에 없어 미확인. 커밋·PR에 Devin 공동 작성자 줄이 붙지 않도록 `attribution = false`도 함께 넣음
- 학습: 무료 등급은 고객 데이터를 모델 학습에 쓸 수 있고 학습 끄기(Allow training)는 유료 등급 설정이라 여기서 끌 수 없음. 무료 계정으로는 비공개 코드에 쓰지 말 것
- 공식 설치 스크립트는 끝에 대화형 로그인 마법사(`devin setup`)를 실행하므로, 모듈이 그 한 줄만 빼고 실행함. 로그인·계정은 설정하지 않음. 첫 실행 때 `devin auth login`으로 로그인하고(`devin auth status`로 확인), 프로젝트 폴더에서 `devin` 실행. 무료 등급은 사용량 한도가 있고 양은 비공개
- 업데이트: 이 단계를 다시 실행


### Grok Build CLI

- Setup: [scripts/setup-grok-build-cli.ps1](scripts/setup-grok-build-cli.ps1) ([Grok Build](https://grok.com/product/build) 터미널 에이전트(`grok` 명령)를 공식 설치 스크립트로 `%USERPROFILE%\.grok\bin`에 설치하고 사용자 PATH에 추가. Grok Build는 Cursor가 SpaceX에 인수된 뒤 2026-11-30에 바뀐 이름이며, 데스크톱 앱(옛 Cursor 에디터)은 설치하지 않음. 위쪽 cursor 단계 비활성은 그대로 둠)
  - 다시 실행 시: `grok` 명령이 실제로 실행되고 사용자 PATH에 설치 폴더가 있으면 건너뜀. PATH만 빠졌으면 그 부분만 고침. 텔레메트리 설정과 공통 규칙은 건너뛸 때도 검사해 빠진 것만 복구
- 텔레메트리: `%USERPROFILE%\.grok\config.toml`의 `[features] telemetry = false`, `feedback = false`, `[telemetry] trace_upload = false`, `mixpanel_enabled = false`로 끔
- 학습·보관: 코드 데이터 보관은 2026-07-12부터 기본 꺼짐이고, TUI에서 `/privacy opt-out`으로 코드 데이터 공유를 끌 수 있음. 계정 쪽 "Improve the model"(grok.com 설정의 Data)은 로그인 뒤 본인이 꺼야 하며 모듈에서 자동화되지 않음
- 로그인·계정은 설정하지 않음. 첫 실행 때 프로젝트 폴더에서 `grok`을 실행해 브라우저로 로그인하고, `/privacy`로 공유가 꺼져 있는지 확인. 무료 등급은 사용량 한도가 있고 양은 비공개
- 업데이트: 이 단계를 다시 실행

### Codex CLI

- Setup: [scripts/setup-codex-cli.ps1](scripts/setup-codex-cli.ps1) ([Codex CLI](https://github.com/openai/codex)를 npm `@openai/codex` 최신으로 설치해 `codex` 명령으로 사용. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `codex` 명령이 있으면 설치는 건너뛰고, 아래 기본값과 텔레메트리만 확인해 빠진 것만 복구
  - 기본값
    - `approval_policy = "on-request"`: 위험한 명령만 실행 전에 승인받음. 평소 명령은 그냥 실행
    - `sandbox_mode = "workspace-write"`: 작업 폴더 안에서는 파일 수정 가능, 폴더 밖과 네트워크는 승인 필요
    - `[windows] sandbox = "elevated"`: Windows에서 관리자 권한 샌드박스 사용. 제한된 샌드박스보다 명령 실패가 적음
    - 모델: 지정하지 않음. Codex 기본 모델을 그대로 씀
- 텔레메트리: 사용 분석이 기본 켜짐. `~/.codex/config.toml`의 `[analytics] enabled = false`로 끔
- 로그인·API 키는 설정하지 않음. 첫 실행에서 OpenAI 계정으로 로그인
- 업데이트: `npm i -g @openai/codex@latest`



### OpenClaw Companion (원격 Gateway 연결)

- Setup: [scripts/setup-openclaw-remote.ps1](scripts/setup-openclaw-remote.ps1) (이 PC에는 Gateway·OpenClaw CLI를 설치하지 않음, 공식 GitHub 릴리스([openclaw-windows-node](https://github.com/openclaw/openclaw-windows-node))의 per-user EXE 설치, NAS의 원격 Gateway에 연결, 로컬 Gateway 자동 복구 끄기, 트레이 앱의 페어링 요청(operator, node)을 Gateway 장비에서 ssh로 승인)
  - 다시 실행 시: 트레이 앱이 있고, 원격 Gateway 연결이 활성 연결이고 token이 같고, 앱 설정의 Gateway 주소가 같고 로컬 자동 복구가 꺼져 있고, 그 연결의 기기가 Gateway에 operator·node로 페어링돼 있으면 건너뜀
- Gateway는 NAS(ds218plus)에서 실행됨 ([compose](../ds218plus/projects/openclaw/compose.yaml)). desktop 전체 Setup의 OpenClaw 단계는 이 원격 연결 하나뿐임
- 설정: Vaultwarden 항목 `OPENCLAW_GATEWAY_URL`(NAS 내부망 주소 `ws://silent-nas.local:18789`, desktop은 집 내부망에서만 연결), `OPENCLAW_GATEWAY_TOKEN`, `OPENCLAW_GATEWAY_SSH` (필수), `OPENCLAW_GATEWAY_SSH_COMMAND` (선택; 없으면 `openclaw`, NAS는 `docker exec openclaw openclaw`). Bitwarden CLI나 잠금 해제된 세션이 없거나 필수 항목이 비어 있으면 경고 후 건너뜀
- Gateway 장비에 비밀번호 없이(ssh 키로) ssh 접속이 돼야 함 (Setup 중 페어링 승인에만 사용). 승인이 안 되면 NAS에서 `docker exec openclaw openclaw devices list`와 `docker exec openclaw openclaw nodes list`로 대기 요청을 확인해 직접 승인할 것
- 텔레메트리: 익명 기능 통계는 기본 꺼짐(opt-in)이라 끌 것이 없음. 일일 업데이트 확인 요청은 기본으로 나감
- 로컬 Gateway용 스크립트([scripts/setup-openclaw-gateway.ps1](scripts/setup-openclaw-gateway.ps1), [scripts/setup-openclaw-companion.ps1](scripts/setup-openclaw-companion.ps1))는 전체 Setup에서 실행하지 않음. 삭제 여부는 정해지지 않아 파일만 남겨 둠
  - `setup-openclaw-gateway.ps1`을 직접 실행하면 공식 설치 스크립트(`https://openclaw.ai/install.ps1`, `-NoOnboard`)로 Node.js(없을 때)와 OpenClaw CLI를 설치한 뒤 onboard·모델·키·Tailscale Serve를 설정함
  - 다시 실행 시: `openclaw` 명령, Gateway 예약 작업과 loopback 설정, 기본 모델과 fallback, Vaultwarden에 있는 OpenRouter·Gemini 키 설정, Tailscale Serve, chat completions 엔드포인트가 모두 갖춰져 있으면 건너뜀. 키 항목을 읽지 못하면 해당 제공자 인증만 생략하고 무료 모델 설정은 계속함


### Claude Code

- Setup: [scripts/setup-claude-code.ps1](scripts/setup-claude-code.ps1) (공식 네이티브 설치 스크립트 `irm https://claude.ai/install.ps1 | iex` 방식, Node.js·npm 불필요)
  - 다시 실행 시: 네이티브 `~\.local\bin\claude.exe`가 실행되고 사용자 PATH에서 옛 npm 설치보다 앞에 있으면 건너뜀. PATH 순서만 어긋나면 그 부분만 고침

#### Claude Code 전역 설정

- Setup: [scripts/setup-claude-settings.ps1](scripts/setup-claude-settings.ps1) (원본 [../../.claude/settings.template.json](../../.claude/settings.template.json)의 키를 `~\.claude\settings.json`에 넣음, 다른 키는 그대로 둠)
  - 다시 실행 시: 원본의 키가 모두 같은 값이고 `permissions.additionalDirectories`에 저장소 경로가 있으면 건너뜀
- 텔레메트리: 사용 지표와 오류 보고가 기본 켜짐. 원본 설정의 `env`에 `DISABLE_TELEMETRY=1`, `DISABLE_ERROR_REPORTING=1`을 넣어 끔 (사용자 `env` 값은 키 단위로 병합해 유지)
- 자동 모드: 원본 설정의 `env`에 `CLAUDE_CODE_AUTO_MODE_SERVER=0`을 넣어 서버 검사 대신 Claude Code 자체 분류기로 검사함. 텔레메트리를 끈 채 FreeLLMAPI 같은 비Claude 경로로 붙여도 자동 모드가 동작함 (2027-02-16부터 이 값은 무시됨)
- `settings.json`은 다른 파일을 불러올 수 없으므로 저장소의 원본을 고친 뒤 이 단계를 다시 실행해 반영함

| 설정 | 값 | 이유 (공통 규칙) |
| --- | --- | --- |
| `attribution` | `commit`, `pr` 모두 빈 값 | 커밋·PR에 AI 공동 작성자 줄을 넣지 않음 |
| `language` | `korean` | 답변과 질문은 한글 |
| `permissions.additionalDirectories` | 저장소 경로 (스크립트가 위치로 계산) | 다른 프로젝트에서도 이 저장소의 규칙·스킬을 묻지 않고 읽음 (편집은 권한 모드대로 물어봄) |
| `permissions.deny`·`ask` | 재귀 강제 삭제·강제 푸시 등 위험 명령 | 고정 패턴은 설정 규칙으로 막거나 확인을 받음. 사용자 규칙과 합쳐서 유지 |
| `hooks.PreToolUse` | [../_shared/hooks/claude-guard.py](../_shared/hooks/claude-guard.py)를 `~/.claude/hooks/`에 복사해 등록 | 명령 내용을 검사해 루트·홈 재귀 삭제와 강제 푸시는 차단, 그 밖의 재귀 삭제와 `git reset --hard`는 확인. 스크립트 오류 시 통과가 아니라 차단 |

- `settings.json`이 올바른 JSON이 아니면 덮어쓰지 않고 실패함


- 애드온 등록 대상은 [AGENTS.md](AGENTS.md)의 정본 표를 따르고, 감지는 설정 폴더가 아니라 실행 파일 존재 기준입니다. 설정 폴더만 있고 실행 파일이 없으면 등록을 건너뛰고 경고를 남깁니다.


### ChatGPT (공식 앱)

- Setup: [scripts/setup-chatgpt.ps1](scripts/setup-chatgpt.ps1) (OpenAI가 winget에 올린 `OpenAI.ChatGPT` 패키지(MSIX)를 설치. 패키지 이름은 `OpenAI.Codex`이며 ChatGPT 앱에 Codex가 합쳐진 배포본임)
  - 다시 실행 시: `OpenAI.Codex` 패키지가 있으면 건너뜀
- 텔레메트리·데이터: 로컬에서 끌 설정은 확인하지 못함. 모델 학습 사용은 계정 설정이라 이 단계에서 바꾸지 않음
- 첫 실행 때 시작 메뉴에서 ChatGPT를 열어 로그인함


### Claude (공식 앱)

- Setup: [scripts/setup-claude.ps1](scripts/setup-claude.ps1) (Anthropic이 winget에 올린 `Anthropic.Claude` 패키지를 사용자 단위로 설치. Claude Code CLI와는 다른 앱임)
  - 다시 실행 시: `%LOCALAPPDATA%\AnthropicClaude\Claude.exe`가 있으면 건너뜀
- 텔레메트리·데이터: 로컬에서 끌 설정은 확인하지 못함. 모델 학습 사용은 계정 설정이라 이 단계에서 바꾸지 않음
- 첫 실행 때 시작 메뉴에서 Claude를 열어 로그인함

### Muse (Meta 공식 앱)

- Setup: [scripts/setup-muse.ps1](scripts/setup-muse.ps1) (Microsoft Store의 `Muse from Meta`를 winget으로 설치, 스토어 ID `9PPFK9B2FP5M`. 공식 배포 경로는 스토어뿐이며 다른 사이트의 설치 파일은 쓰지 않음)
  - 다시 실행 시: `Facebook.Muse` 패키지가 있으면 건너뜀
- 텔레메트리·데이터: 로컬에서 끌 설정은 확인하지 못함. 모델 학습 사용은 계정 설정(`Settings > Data controls > Help improve our AI models`)이라 이 단계에서 바꾸지 않음
- 첫 실행 때 시작 메뉴에서 Muse를 열어 로그인함

### muse-cli (비공식 터미널 클라이언트)

- Setup: [scripts/setup-muse-cli.ps1](scripts/setup-muse-cli.ps1) ([nikships/muse-cli](https://github.com/nikships/muse-cli), MIT. 공식 Windows 설치 스크립트로 uv, PyPI의 `muse-cli` 명령, 에이전트 스킬, 전체 화면 앱용 Bun을 설치하고 앱은 열지 않음)
  - 다시 실행 시: `muse-cli` 명령과 `~\.agents\skills\muse-cli\SKILL.md`가 있고 아래 환경 변수가 맞으면 건너뜀
- 텔레메트리·데이터: 하루 한 번 PyPI에서 새 버전을 확인하는 기능이 있어 사용자 환경 변수 `MUSE_NO_UPDATE_CHECK=1`을 넣어 끔
- 로그인은 자동화하지 않음. 브라우저 로그인을 빌려 쓰는 방식이라 처음 한 번 `muse-cli auth export`를 손으로 실행함
- 업데이트: `muse-cli update`

### Pickle (공식 앱)

- Setup: [scripts/setup-pickle.ps1](scripts/setup-pickle.ps1) (공식 사이트 [pickle.com](https://pickle.com)에서 현재 Windows용 `.msix` 링크를 읽어 `downloads.pickle.com`에서 받아 설치. 파일명에 버전이 들어가 버전을 고정하지 않음. Windows 11 24H2 이상 필요)
  - 다시 실행 시: `Pickle.Desktop` 패키지가 있으면 건너뜀
- 텔레메트리·데이터: 로컬에서 끌 설정은 확인하지 못해 이 단계에서 바꾸지 않음. 계정·데이터 설정은 앱 안에서 함
- 첫 실행 때 시작 메뉴에서 Pickle을 열어 로그인함
- 샌드박스: [scripts/setup-sandbox.ps1](scripts/setup-sandbox.ps1) (Windows Sandbox 기능을 켜고, 열 때마다 샌드박스 안에 Pickle·Firefox·Muse를 자동 설치·실행하는 `tmp\sandbox\sandbox.wsb`를 준비함. Muse는 공용 `setup-winget.ps1`로 winget을 먼저 깔고 지역을 호스트와 같게 맞춘 뒤 `setup-muse.ps1`로 Store 앱을 설치함(샌드박스 기본 지역 '세계'는 Store 소스가 거부함). 단계별 결과는 `tmp\sandbox\install-steps.log`에 남음. 설치 파일은 `pickle.com/download/windows`에서 최신 `.msix`를 받아 씀. Firefox 프로필은 `tmp\sandbox\firefox-profile`에 남아 Pickle 구글 로그인 세션이 재사용됨(처음 한 번만 로그인, 프로필은 자격증명으로 취급). 기본 브라우저 변경은 UCPD가 막아 `MSEdgeHTM` 열기 명령을 Firefox로 덮어 http/https를 Firefox로 보냄. Muse 로그인은 매번 직접 함. 같은 계정이면 일일 사용량 한도는 본체와 공유함)
  - 다시 실행 시: 샌드박스 기능이 켜져 있고 설정 파일·`.msix`·로그인 자동 실행 예약 작업이 준비돼 있으면 건너뜀
  - 사용법: 로그인하면 샌드박스가 자동으로 열리고 Pickle·Firefox·Muse(Microsoft Store 공식 앱) 설치·실행이 자동 시작됨. Pickle 구글 로그인은 처음 한 번만 직접 하고, Muse 로그인은 매번 직접 함
  - 창 위치·크기: `.wsb`에는 창 위치 항목이 없어, 로그인 예약 작업이 실행 스크립트(`tmp\sandbox\open-sandbox.ps1`)로 샌드박스를 열고 창이 뜨면 설정대로 옮김(포커스 비방해). 설정은 `tmp\sandbox\window.json`이며 기본값은 `{"monitor": "primary", "position": "center", "widthRatio": 0.8, "heightRatio": 0.8}`임. `monitor`는 `"primary"`·모니터 번호·장치 이름, `position`은 `"center"`·`"left"`·`"right"`·`"top"`·`"bottom"` 또는 `x`/`y` 좌표, 크기는 `widthRatio`/`heightRatio`(작업 영역 대비 0~1 소수값) 또는 `width`/`height`(픽셀)를 씀. 좌표를 코드에 박지 않고 설정으로 뺀 범용 방식임. 설정 형식이 JSON인 이유는 PowerShell이 기본으로 읽을 수 있는 형식(JSON·XML·PSD1·CSV) 중 설정에 가장 맞기 때문이며, INI·YAML·JSONL은 기본으로 못 읽음(JSONL은 로그 기록용)

### Hermes Agent

- Setup: [scripts/setup-hermes-agent.ps1](scripts/setup-hermes-agent.ps1) ([Hermes Agent](https://hermesagent.com)를 공식 설치 스크립트로 `%LOCALAPPDATA%\hermes`에 설치하고 `hermes` 명령을 사용자 PATH에 추가. 설정 마법사와 로그인 백그라운드 서비스는 건너뜀)
  - 다시 실행 시: `hermes` 명령과 사용자 PATH가 있으면 건너뜀. PATH만 빠졌으면 그 부분만 고침
- 텔레메트리: 공유 지표는 opt-in이라 첫 실행 때 "Share with Nous"를 물음. `telemetry.shared_metrics.enabled/send = false`와 `offer_version = 2`를 미리 넣어 묻지 않고 수집·전송도 끔 (`offer_version`이 없으면 옛 답으로 보고 한 번 더 물음)
- 기본 모델은 Nous Portal 무료 모델로 보장하고 계정은 설정하지 않음. Junie·Kilo·Freebuff를 Hermes 모델로 쓰는 `custom:agent-bridge` provider는 아래 Hermes agent-bridge 연결 단계가 등록함 (의존성: Python + Hermes Agent + Junie CLI + Kilo CLI + Freebuff CLI + agent-bridge middleware)
- 업데이트: `hermes update`

### Hermes Desktop

- Setup: [scripts/setup-hermes-desktop.ps1](scripts/setup-hermes-desktop.ps1) (공식 Hermes Desktop MSIX 번들 1.1.1(패키지 버전 2026.8587.2368.0, `NousResearch.HermesBundled`)을 SHA-256 확인 후 설치. 앱에 포함된 `hermes` 명령과 CLI가 같은 `%LOCALAPPDATA%\hermes`를 공유. Windows 11 22H2(빌드 22621) 이상, x64/ARM64 필요. 다운로드 약 3.3GB, x64 설치 약 1.8GB, 시스템 드라이브 여유 8GB 이상 필요)
  - 다시 실행 시: 설치됨 + 버전이 목표 이상 + 앱 실행 파일과 포함된 `hermes --version`이 정상이면 건너뜀. 목표보다 새 버전이면 앱 자체 업데이트가 적용된 것으로 보고 건너뜀. 구버전이면 같은 번들로 갱신
  - Windows 11 22H2 미만이면 MSIX 앱을 공식 배포하지 않아 건너뜀. CLI는 `setup-hermes-agent.ps1`이 설치하며, 데스크톱 앱이 필요하면 공식 문서의 `install.ps1` 또는 WSL2 안내를 따름
- 중복 방지: Microsoft Store판 등 다른 Nous Research 패키지가 이미 있으면 패키지 식별자가 달라 중복 설치하지 않고 건너뜀. 해당 설치를 쓰거나 제거한 뒤 다시 실행
  - MSIX는 사용자별 설치이므로 전체 Setup을 앱을 사용할 같은 계정으로 실행
- 텔레메트리: 설치 프로그램은 로컬 텔레메트리 끄기 스위치를 노출하지 않음. 앱 안의 개인정보·분석 설정은 사용자가 조정. 이 모듈은 서명된 패키지를 설치만 하고 텔레메트리를 켜거나 끄지 않음
- 계정·모델: 설정하지 않음. 첫 실행에서 로그인/모델 설정
- 업데이트: 앱 내 업데이트(자동) 또는 `hermes update`(CLI). 이 모듈은 초기 버전을 1.1.1로 고정

### Hermes Mobile

- Setup: [scripts/setup-hermes-mobile.ps1](scripts/setup-hermes-mobile.ps1) (아이폰·안드로이드 Hermes 앱이 desktop 게이트웨이에 내부망으로 붙게 웹 화면을 내부 IP에 묶고 `<컴퓨터이름>.local` hostname을 허용, 방화벽은 같은 내부망만 허용, 게이트웨이 로그인 자동 시작과 모바일 연결 플러그인 설치. 비밀번호가 없을 때만 터미널에서 입력받아 설정)
  - 다시 실행 시: 설정값·비밀번호·방화벽 규칙·플러그인·자동 시작이 갖춰지고 게이트웨이가 대화형 세션에서 hostname과 IP 양쪽 로그인 화면에 응답하면 건너뜀. 일부만 돼 있으면 빠진 부분만 고침
- 앱에서는 Connect to a Self-Hosted Server를 골라 `http://<컴퓨터이름>.local:9120` 입력. 내부망 HTTP라 집 밖에서는 닿지 않음
- SSH 같은 세션 0에서 실행하면 건너뜀. desktop 화면 세션에서 실행할 것
- 이름이 Hermes로 시작하고 TCP 9120을 모든 주소에 연 방화벽 규칙은 지움. 같은 내부망만 허용하는 규칙만 남김



### Hermes agent-bridge 연결

- Setup: [scripts/setup-hermes-agent-bridge.ps1](scripts/setup-hermes-agent-bridge.ps1) (Hermes에서 Junie·Kilo·Freebuff를 `/model custom:agent-bridge:junie`·`custom:agent-bridge:kilo`·`custom:agent-bridge:freebuff`로 쓰게 연결. `tools/silent-tray/agent-bridge/config.json`의 localhost 포트·토큰·세 모델 활성화, `agent-bridge` 로그온 작업, Hermes `config.yaml`의 `providers.agent-bridge`와 `.env`의 `AGENT_BRIDGE_API_KEY`를 보장하고, 옛 이름 `custom:agent-relay` 등록과 옛 `.env` 키는 지움. 토큰 값은 출력하지 않고, 고치는 설정 파일은 백업함. 저장소 안 파일 백업은 토큰이 커밋되지 않게 `%LOCALAPPDATA%\silent-sdk\backups`에 둠. `providers.agent-bridge`와 `model_overrides.custom:agent-bridge` 블록은 표준 형태로 덮어씀)
  - 다시 실행 시: 위 값이 모두 맞고 middleware `/v1/models`에 `junie`·`kilo`·`freebuff`가 보이면 건너뜀. 빠진 부분만 복구하고, bridge 설정을 고치면 middleware를 재시작해 다시 확인함. `agent-bridge` 작업을 일부러 꺼 뒀으면 되살리지 않음
- 의존성: Python·Freebuff CLI·Kilo CLI·Hermes Agent·Junie CLI 단계 뒤에 실행함. 세 CLI 명령이 없으면 실패로 알리고, 로그인은 확인하지 않음. Freebuff 모델은 별도 freebuff-bridge(`127.0.0.1:7799`, [tools/silent-tray/agent-bridge/setup-freebuff-bridge.ps1](../../tools/silent-tray/agent-bridge/setup-freebuff-bridge.ps1))도 떠 있어야 답함. 이 브리지 설치는 desktop 전체 셋업에 포함되지 않고, 작업이 이미 등록돼 켜져 있으면 이 단계가 멈춘 브리지를 다시 시작해 health를 확인함. 작업을 일부러 꺼 뒀으면 되살리지 않음
- 텔레메트리: 이 단계가 추가하는 수집은 없음. middleware는 `127.0.0.1`에만 바인딩하고 `usage.log`에 대화 본문과 토큰을 기록하지 않음
- 적용: provider를 고친 뒤에는 Hermes 게이트웨이·Desktop 앱을 재시작해야 새 이름이 보이고, 기존 방에서는 `/model custom:agent-bridge:junie` 등으로 모델을 다시 골라야 함
- 구조와 어댑터 설명: [tools/silent-tray/agent-bridge/README.md](../../tools/silent-tray/agent-bridge/README.md)


### AI 에이전트 공통 규칙 연결

- Setup: [scripts/lib-agent-rules.ps1](scripts/lib-agent-rules.ps1) (전용 단계 없음: 각 에이전트 설치 스크립트가 설치를 마치면 자기 전역 지침서에만 저장소 루트 [AGENTS.md](../../AGENTS.md)를 따르라는 블록을 넣고, 지침서가 없으면 만듦. 설치가 실패하면 규칙을 적용하지 않음)
  - 다시 실행 시: 에이전트 설치 단계가 건너뜀(SKIP)이어도 규칙 블록·스킬 복사본·링크를 검사해 바뀐 것만 갱신하고, 바뀐 것이 있으면 SKIP으로 표시하지 않음. 설치된 에이전트의 지침서가 모두 AGENTS.md 경로를 담고 있고, OpenCode `opencode.json`의 `instructions`에도 경로가 있고, 공용 스킬 복사본이 저장소와 같고, `.claude/skills` 링크와 `~\.claude\skills\<스킬>` 링크가 모두 있으면 건너뜀. 빠진 곳에만 추가하고, 바뀐 스킬만 다시 복사
- 대상 (설정 폴더가 있는 에이전트만, 새 에이전트는 `lib-agent-rules.ps1`의 `$script:AgentRulesTable`에 한 줄 추가)

| 에이전트 | 지침서 | 연결 방식 |
| --- | --- | --- |
| Claude Code | `~\.claude\CLAUDE.md` | `@<경로>` 불러오기 (항상 읽힘) |
| OpenCode | `~\.config\opencode\AGENTS.md`, `~\.config\opencode\opencode.json` | 경로를 읽고 따르라는 문장 + `instructions`에 경로 추가 (항상 읽힘, AGENTS.md 안의 경로는 자동으로 읽지 않으므로) |
| Kilo | `~\.config\kilo\AGENTS.md` | 경로를 읽고 따르라는 문장 (전역 AGENTS.md를 자동으로 읽음) |
| OpenClaw | `<작업 폴더>\AGENTS.md` (기본 `~\.openclaw\workspace`) | 경로를 읽고 따르라는 문장 |
| Codex | `~\.codex\AGENTS.md` | 경로를 읽고 따르라는 문장 (전역 지침서로 자동으로 읽음) |
| Gemini CLI | `~\.gemini\GEMINI.md` | 경로를 읽고 따르라는 문장 (전역 지침서로 자동으로 읽음) |
| Cline CLI | `~\.agents\AGENTS.md` | 경로를 읽고 따르라는 문장 (Cline CLI가 읽는 전역 규칙 파일) |
| Antigravity CLI | `~\.gemini\AGENTS.md` | 경로를 읽고 따르라는 문장 (Antigravity가 읽는 전역 규칙 파일) |
| Hermes Agent | `%LOCALAPPDATA%\hermes\SOUL.md` (`HERMES_HOME`이 있으면 그 폴더) | 경로를 읽고 따르라는 문장 (매 실행 시 `SOUL.md`를 읽음) |
| Kiro CLI | `~\.kiro\steering\AGENTS.md` | 경로를 읽고 따르라는 문장 (전역 steering으로 항상 포함됨) |
| Devin CLI | `%APPDATA%\devin\AGENTS.md` | 경로를 읽고 따르라는 문장 (전역 규칙으로 자동으로 읽음) |
| Junie CLI | (별도 전역 `AGENTS.md` 연결 없음 — `.junie/` 및 `agent-bridge` 연동) | `tools/silent-tray/agent-bridge/` `junie` 어댑터 경유 |
| Freebuff | (별도 전역 `AGENTS.md` 연결 없음 — `Freebuff-OWUI` PTY 브리지) | `tools/silent-tray/agent-bridge/` `freebuff` 어댑터 경유 |
| Grok Build | (별도 전역 `AGENTS.md` 연결 없음 — `agent-bridge` `cli` 어댑터) | `tools/silent-tray/agent-bridge/` 경유 |
| DuckChat (`duck.ai`) | (로컬 CLI 래퍼 — 별도 전역 규칙 없음) | `agent-bridge` `cli` 어댑터 경유 (`agent-bridge/slack` / `agent-bridge/agentpeerchat`) |

- 전체 에이전트 통합표(무료 한도·리셋 시각·예약작업·데이터 학습·`as-is` 우선순위): [../../docs/architecture/agent-free-quota-resets.md](../../docs/architecture/agent-free-quota-resets.md)
- 공용 자동 작업 재개(Auto-Resume) 알고리즘: [../../docs/architecture/agent-auto-resume.md](../../docs/architecture/agent-auto-resume.md)
- 통합 중계기(`agent-bridge`) 어댑터 구조: [../../tools/silent-tray/agent-bridge/README.md](../../tools/silent-tray/agent-bridge/README.md)

- 폴더 신뢰: 신뢰 확인 화면이 있는 에이전트는 홈 폴더를 신뢰 목록에 등록해 첫 실행 확인을 없앰 (`Set-AgentFolderTrust`). 대상은 Copilot CLI(`~\.copilot\config.json` `trustedFolders`), Gemini CLI(`~\.gemini\trustedFolders.json` `TRUST_FOLDER`), Antigravity CLI(`trustedWorkspaces`), Cline CLI(`~\.cline\data\settings\trusted-workspaces.json`), Codex(`~\.codex\config.toml` `trust_level`), Claude Code(`~\.claude.json` `hasTrustDialogAccepted`)이며, 다시 실행 시 등록 여부를 검사해 빠졌으면 복구하고 SKIP 판단에도 포함. Gemini·Copilot은 홈 등록으로 하위 폴더까지 신뢰되고, 나머지는 정확한 경로 단위라 홈에서 시작할 때만 적용됨. Kiro·Junie는 인증 마커 방식이라 자동 등록하지 않고, Devin·Grok Build는 저장 위치 미확인, OpenCode·Kilo·Hermes·OpenClaw·DuckChat은 신뢰 화면이 없음
- 지침서와 `opencode.json`의 기존 내용은 그대로 둠
- 스킬: 원본은 이 PC의 저장소 `.agents/skills` (git에 올리지 않음, OpenCode·Kilo·Codex·Gemini CLI가 저장소에서 바로 읽음). Claude Code용 `.claude/skills`는 이 폴더를 가리키는 링크(junction)로 만듦 (실제 폴더가 있으면 경고만 하고 그대로 둠). 이 폴더가 없으면 링크와 스킬 복사는 건너뜀. 저장소 밖에서 일하는 OpenClaw에는 공용 스킬(`oss-review`, `openclaw-ops`, `free-model-check`)을 `~\.openclaw\skills`로 복사 (공용 스킬 목록은 `lib-agent-rules.ps1`의 `$script:AgentRulesSharedSkills`)
  - 복사본에는 `.silent-sdk-managed` 표시 파일을 남기고, 목록에서 빠진 스킬은 이 표시가 있는 복사본만 지움 (다른 곳에서 설치한 스킬은 건드리지 않음)
  - 같은 이름인데 표시가 없는 스킬은 덮어쓰지 않고 경고만 표시 (지우면 다음 실행 때 저장소 스킬로 복사)
- 모든 프로젝트에서 저장소 스킬 쓰기: Claude Code 개인 스킬 폴더 `~\.claude\skills`에 저장소 스킬마다 `<스킬>` 링크(junction)를 만듦 (복사하지 않으므로 저장소에서 고치면 바로 반영)
  - 저장소에서 지운 스킬의 링크는 지움 (저장소 스킬 원본은 건드리지 않음). 다른 곳에서 설치한 스킬(예: opencli)은 그대로 둠
  - 같은 이름의 실제 폴더가 있으면 덮어쓰지 않고 경고만 표시



</details>

<details>
<summary><strong>5. 스킬 · 플러그인 · MCP · 자동화 (19개 항목)</strong></summary>

### Humanizer 스킬

- Setup: [scripts/setup-humanizer.ps1](scripts/setup-humanizer.ps1) ([blader/humanizer](https://github.com/blader/humanizer) 스킬을 `npx skills`로 전역 설치해 `~\.agents\skills\humanizer`에 두고 Claude Code와 OpenCode에서 `/humanizer`로 사용. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `~\.agents\skills\humanizer\SKILL.md`가 있으면 건너뜀
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
- 업데이트: `npx skills update -g`


### korean-humanizer 스킬

- Setup: [scripts/setup-korean-humanizer.ps1](scripts/setup-korean-humanizer.ps1) ([NomaDamas/k-skill](https://github.com/NomaDamas/k-skill)의 korean-humanizer 스킬을 `npx skills`로 전역 설치해 `~\.agents\skills\korean-humanizer`에 두고 Claude Code와 OpenCode에서 `/korean-humanizer`로 사용. 한국어 글에서 AI 티가 나는 표현(번역체, AI 상투어 등)을 걷어내는 스킬. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `~\.agents\skills\korean-humanizer\SKILL.md`가 있으면 건너뜀
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
- 업데이트: `npx skills update -g`


### find-skills 스킬

- Setup: [scripts/setup-find-skills.ps1](scripts/setup-find-skills.ps1) ([vercel-labs/skills](https://github.com/vercel-labs/skills)의 find-skills 스킬을 `npx skills`로 전역 설치해 `~\.agents\skills\find-skills`에 두고, 에이전트가 skills.sh에서 설치할 스킬을 찾아 설치 수와 출처를 보고 추천하게 함. 앞선 Node.js 단계에서 설치한 Node.js 사용)
  - 다시 실행 시: `~\.agents\skills\find-skills\SKILL.md`가 있으면 건너뜀
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행. 에이전트가 나중에 직접 돌리는 `npx skills find`에는 이 설정이 적용되지 않음
- 업데이트: `npx skills update -g`
- 주의: 찾은 스킬은 에이전트 권한 전체로 실행되므로 설치 전에 스킬 내용과 출처를 확인할 것


### Superpowers

- Setup: [scripts/setup-superpowers.ps1](scripts/setup-superpowers.ps1) ([Superpowers](https://github.com/obra/superpowers) 스킬·플러그인을 설치된 에이전트에 맞는 방식으로 설치)
  - Claude Code: 공식 마켓플레이스에서 `superpowers` 플러그인을 사용자 범위로 설치
  - OpenCode: `superpowers`를 플러그인으로 설치
  - Kilo·Devin CLI·OpenClaw: 공식 플러그인이 없어 스킬만 `npx skills`로 설치 (OpenCode·Kilo는 `~\.agents\skills`, Devin CLI는 공용 `~\.agents\skills`를 읽음, OpenClaw는 `~\.openclaw\skills`)
  - 다시 실행 시: 각 에이전트의 플러그인이 설정에 있고 스킬 폴더에 `SKILL.md`가 모두 있으면 건너뜀. 빠진 부분만 설치
- 텔레메트리: 스킬·플러그인 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
  - 업데이트: Claude Code `claude plugin update superpowers@claude-plugins-official`, OpenCode `opencode plugin update`, `npx skills update -g`


### Ponytail

- Setup: [scripts/setup-ponytail.ps1](scripts/setup-ponytail.ps1) ([Ponytail](https://github.com/DietrichGebert/ponytail) 스킬·플러그인을 설치된 에이전트에 맞는 방식으로 설치)
  - Claude Code: 공식 마켓플레이스에서 `ponytail` 플러그인을 사용자 범위로 설치
  - OpenCode·Kilo: `ponytail`을 플러그인으로 설치
  - OpenClaw: `ponytail`과 관련 명령 5개를 ClawHub로 설치
  - 다시 실행 시: 각 에이전트의 플러그인이 설정에 있고 OpenClaw 스킬이 모두 있으면 건너뜀. 빠진 부분만 설치
- 텔레메트리: 스킬·플러그인 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
  - 업데이트: Claude Code `claude plugin update ponytail@ponytail`, OpenCode `opencode plugin update`, Kilo `kilo plugin @dietrichgebert/ponytail --global --force`, OpenClaw `openclaw skills update --all --global`


### Anthropic 스킬

- Setup: [scripts/setup-anthropic-skills.ps1](scripts/setup-anthropic-skills.ps1) ([Anthropic 스킬](https://github.com/anthropics/skills)을 설치된 에이전트에 맞는 방식으로 설치)
  - Claude Code: 공식 마켓플레이스에서 `document-skills`, `example-skills` 플러그인을 사용자 범위로 설치
  - OpenCode·Kilo·Devin CLI·OpenClaw: `npx skills`로 설치 (OpenCode·Kilo는 `~\.agents\skills`, Devin CLI는 공용 `~\.agents\skills`를 읽음, OpenClaw는 `~\.openclaw\skills`)
  - 스킬 구성: `document-skills`의 xlsx·docx·pptx·pdf와 `example-skills`의 12개 스킬. 문서 스킬은 처음 사용할 때 필요한 Python·npm 패키지를 설치해야 할 수 있음
  - 다시 실행 시: Claude Code 플러그인이 설치돼 있고 스킬 폴더에 `SKILL.md`가 모두 있으면 건너뜀. 빠진 부분만 설치
- 텔레메트리: 스킬 자체는 텔레메트리가 없음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
  - 업데이트: Claude Code `claude plugin update <플러그인 ID>`, `npx skills update -g`

- Setup: [scripts/setup-home-assistant-skills.ps1](scripts/setup-home-assistant-skills.ps1) ([Home Assistant 스킬](https://github.com/homeassistant-ai/skills)을 설치된 에이전트에 맞는 방식으로 설치)
  - Claude Code: 공식 마켓플레이스에서 `home-assistant-skills` 플러그인을 사용자 범위로 설치
  - OpenCode·Kilo·Devin CLI·OpenClaw: `npx skills`로 `home-assistant-best-practices` 스킬 설치
  - silent 환경 전용 규칙은 저장소 스킬 `.agents/skills/home-assistant`에 쌓음
  - 다시 실행 시: Claude Code 플러그인이 설치돼 있고 스킬 폴더에 `SKILL.md`가 있으면 건너뜀. 빠진 부분만 설치


### Arena 스킬 (Junie)

- Setup: [scripts/setup-arena-skill.ps1](scripts/setup-arena-skill.ps1) ([Jakeschincariol/arena-skill](https://github.com/Jakeschincariol/arena-skill)의 스킬 파일과 MIT `LICENSE`를 Junie 사용자 전역 `~\.junie\skills\arena`에 복사)
  - Junie CLI가 설치된 경우에만 등록. `/skills`에서 발견 여부를 확인하고, 사용 전 실행 호출 수를 확인할 것
  - 다시 실행 시: 필수 파일 5개가 모두 있으면 건너뜀. 빠진 파일만 채우며 기존 파일은 덮어쓰지 않음
- 원본은 Claude Code의 `Agent` 도구와 `CLAUDE_SKILL_DIR`을 사용하며 Python 3.8 이상이 필요하다고 명시함. Junie가 스킬 폴더를 인식하는 것과 Arena 실행 호환성은 별개이며, Junie에서 토너먼트는 검증하지 않음
- 비용: 기본 100개 모드는 595회, `--quick` 16개 모드는 91회 하위 에이전트 호출


### Claude Code Setup 플러그인

- Setup: [scripts/setup-claude-code-setup.ps1](scripts/setup-claude-code-setup.ps1) ([claude-code-setup](https://github.com/anthropics/claude-plugins-official/tree/main/plugins/claude-code-setup) 플러그인을 Claude Code에 설치. 공식 마켓플레이스 `claude-plugins-official` 사용)
  - 다시 실행 시: 플러그인이 이미 설치돼 있으면 건너뜀
- 텔레메트리: 플러그인 자체는 텔레메트리가 없음
- 코드베이스를 분석해 훅·스킬·MCP 서버·서브에이전트·슬래시 명령 자동화를 추천하는 읽기 전용 스킬. Claude Code 전용
- 사용: Claude Code에서 프로젝트 자동화 추천을 요청


### fluent-korean

- Setup: [scripts/setup-fluent-korean.ps1](scripts/setup-fluent-korean.ps1) ([fluent-korean](https://github.com/snflkd/fluent-korean) 한국어 지침을 설치된 전 에이전트의 전역 지침 파일에 마커 블록으로 적용. 본문 원본과 토글 도구는 [tools/fluent-korean](../../tools/fluent-korean/README.md))
  - 다시 실행 시: 토글 상태가 기록돼 있으면 건너뜀. 꺼둔 에이전트를 다시 켜지 않음
- 텔레메트리: 지침 본문뿐이라 텔레메트리가 없음
- 조사·어미가 붙은 완전한 한국어 문장으로 답하게 하는 지침. Claude Code만이 아니라 설치된 전 에이전트 대상
- 사용: `tools\fluent-korean\toggle-fluent-korean.ps1 on|off|status`로 켜고 끄기. 새 세션부터 적용

### Context7 MCP

- Setup: [scripts/setup-context7-mcp.ps1](scripts/setup-context7-mcp.ps1) (설치된 AI 에이전트에 Context7 MCP `context7`를 등록. 서버는 `npx -y @upstash/context7-mcp`로 실행되고, 최신 라이브러리 공식 문서를 가져와 에이전트가 옛 API를 지어내지 않게 함)
- Setup: [scripts/setup-github-mcp.ps1](scripts/setup-github-mcp.ps1) (공식 GitHub MCP `ghcr.io/github/github-mcp-server`를 `Claude Code`·`Codex`·`Gemini CLI`에 Docker stdio로 등록. 구 `@modelcontextprotocol/server-github`는 2025-04 지원 종료로 미사용. 인증은 `GITHUB_PERSONAL_ACCESS_TOKEN` 환경변수)
  - Claude Code·OpenCode·Codex·Gemini CLI·OpenClaw: 각 CLI의 `mcp add`로 사용자 범위에 등록 (OpenClaw는 `--no-probe`)
  - Kilo: `kilo mcp add`가 대화형 입력만 받아서 `~\.config\kilo\kilo.jsonc`의 `mcp` 키에 직접 추가
  - Devin CLI: `%APPDATA%\devin\mcp_config.json`의 `mcpServers` 키에 직접 추가
  - 사용법: 에이전트에게 라이브러리 문서를 확인하라고 하면 Context7 도구로 최신 문서를 조회함. API 키 없이 동작하고, 키를 넣으면 사용량 한도가 늘어남
  - 다시 실행 시: 각 에이전트의 `mcp list`에 `context7`가 있으면 건너뜀. 없는 에이전트만 등록
- 텔레메트리: stdio 서버는 텔레메트리가 기본 꺼짐이라 끌 것이 없음
  - 업데이트: 서버가 `npx`로 실행되므로 별도 업데이트 없이 최신 패키지를 사용

### REA MCP

- Setup: [scripts/setup-rea.ps1](scripts/setup-rea.ps1) ([REA](https://github.com/morluto/rea)를 npm `rea-agents` 최신으로 설치하고, `rea setup --yes --all-detected`로 감지된 에이전트 전체에 MCP 서버와 번들 스킬을 등록. 에이전트와 Node.js 설치 뒤에 실행)
  - 다시 실행 시: `rea` 명령이 있으면 설치는 건너뛰고 등록만 다시 맞춤 (기존 설정은 REA가 백업)
- 텔레메트리: 분석이 로컬에서 돌고 텔레메트리가 없어 끌 것이 없음
- 소스 코드 없는 앱(네이티브 바이너리, Electron, .NET, APK, 웹사이트)을 에이전트가 분석하게 하는 MCP 도구. 분석은 로컬에서 하고 앱을 외부로 올리지 않음
- Hopper(네이티브 심층 분석)는 설치하지 않음. JS/Electron·.NET 분석은 없이 동작
- 업데이트: `rea update` 후 이 단계를 다시 실행해 등록 갱신. 에이전트 재시작 필요

### Chrome DevTools MCP

- Setup: [scripts/setup-chrome-devtools-mcp.ps1](scripts/setup-chrome-devtools-mcp.ps1) (설치된 AI 에이전트에 Chrome DevTools MCP `chrome-devtools`를 등록. 서버는 `npx -y chrome-devtools-mcp@latest --no-usage-statistics`로 실행되고, 처음 도구를 쓸 때 크롬을 직접 띄움)
  - Claude Code: 공식 플러그인 `chrome-devtools-mcp@chrome-devtools-plugins`로 설치 (MCP와 디버깅·성능 분석 스킬 7개가 함께 들어감)
  - OpenCode·Codex·Gemini CLI: 각 CLI의 `mcp add`로 사용자 범위에 등록
  - Kilo: `kilo mcp add`가 대화형 입력만 받아서 `~\.config\kilo\kilo.jsonc`의 `mcp` 키에 직접 추가
  - Devin CLI: `%APPDATA%\devin\mcp_config.json`의 `mcpServers` 키에 직접 추가
  - OpenClaw: `openclaw mcp add`로 등록 (`--no-probe`: Gateway가 실행 중이면 probe를 거부하므로). 텔레그램으로 원격 조작되는 에이전트가 이 PC의 크롬을 제어할 수 있게 됨
  - npx(Node.js)와 Google Chrome이 없으면 실패로 안내. Chrome은 `setup-chrome.ps1`이 먼저 설치
  - Claude Code 플러그인은 서버 인자를 지정할 수 없어 사용 통계 옵트아웃이 적용되지 않음. 업데이트는 `claude plugin update chrome-devtools-mcp@chrome-devtools-plugins`
  - 다시 실행 시: 각 에이전트의 `mcp list`(Claude Code는 `plugin list`)에 `chrome-devtools`가 있으면 건너뜀. 없는 에이전트만 등록
- 텔레메트리: 사용 통계와 CrUX URL 조회가 기본 켜짐. 등록 인자 `--no-usage-statistics --no-performance-crux`와 전역 설정 `%LOCALAPPDATA%\Google\cd4a\config.json`의 `usageStatistics/performanceCrux = false`로 끔 (전역 설정은 Claude Code 플러그인 경로까지 적용)
- Cline CLI는 MCP를 CLI로 등록하는 명령이 없어 대상에서 제외 (지침서 연결은 위 AI 에이전트 공통 규칙 연결에 포함)


### Playwright MCP

- Setup: [scripts/setup-playwright-mcp.ps1](scripts/setup-playwright-mcp.ps1) (설치된 AI 에이전트에 Playwright MCP `playwright`를 등록. 서버는 `npx -y @playwright/mcp@latest`로 실행되고, 접근성 스냅샷 기반으로 브라우저를 조작함)
  - Claude Code·OpenCode·Codex·Gemini CLI·OpenClaw: 각 CLI의 `mcp add`로 사용자 범위에 등록 (OpenClaw는 `--no-probe`)
  - Kilo: `kilo mcp add`가 대화형 입력만 받아서 `~\.config\kilo\kilo.jsonc`의 `mcp` 키에 직접 추가
  - Devin CLI: `%APPDATA%\devin\mcp_config.json`의 `mcpServers` 키에 직접 추가
  - 브라우저는 처음 도구를 쓸 때 Playwright가 자체 다운로드하므로 Google Chrome 설치는 필요 없음
  - 사용법: 에이전트에게 웹페이지 열기, 클릭, 입력 같은 브라우저 조작을 시키면 Playwright 도구로 실행함
  - 다시 실행 시: 각 에이전트의 `mcp list`에 `playwright`가 있으면 건너뜀. 없는 에이전트만 등록
- 텔레메트리: 패키지에 텔레메트리가 없어 끌 것이 없음
  - 업데이트: 서버가 `npx -y @playwright/mcp@latest`로 실행되므로 별도 업데이트 없이 최신 패키지를 사용

### Windows-MCP

- Setup: [scripts/setup-windows-mcp.ps1](scripts/setup-windows-mcp.ps1) (설치된 AI 에이전트에 [Windows-MCP](https://github.com/CursorTouch/Windows-MCP) `windows-mcp`를 등록. 서버는 `uvx windows-mcp serve`로 실행되고, UI Automation 트리로 Windows 앱 화면을 읽고 조작함)
  - Claude Code·OpenCode·Codex·Gemini CLI·OpenClaw: 각 CLI의 `mcp add`로 사용자 범위에 등록 (OpenClaw는 `--no-probe`)
  - Kilo: `kilo mcp add`가 대화형 입력만 받아서 `~\.config\kilo\kilo.jsonc`의 `mcp` 키에 직접 추가
  - Devin CLI: `%APPDATA%\devin\mcp_config.json`의 `mcpServers` 키에 직접 추가
  - uv가 없으면 실패로 안내. Python 3.14 런타임은 uv가 자동으로 받아옴
  - 사용법: 에이전트에게 Windows 앱 화면 확인, 설정 변경, 설치 마법사 진행 같은 데스크톱 조작을 시키면 Windows-MCP 도구로 실행함. 클릭·입력은 포커스를 가져가므로 사용자가 장비를 쓰는 중에는 쓰지 않음
  - 다시 실행 시: 각 에이전트의 `mcp list`에 `windows-mcp`가 있으면 건너뜀. 없는 에이전트만 등록
- 텔레메트리: 익명 사용 텔레메트리가 기본 켜짐. 등록 환경 변수 `ANONYMIZED_TELEMETRY=false`로 끔
  - 업데이트: 서버가 `uvx windows-mcp serve`로 실행되므로 별도 업데이트 없이 최신 패키지를 사용

### OpenCLI

- Setup: [scripts/setup-opencli.ps1](scripts/setup-opencli.ps1) ([OpenCLI](https://github.com/jackwener/OpenCLI) 공식 권장 Windows 설치인 OpenCLIApp 최신 버전을 사용자 단위로 무인 설치)
  - 다시 실행 시: `opencli` 명령이 있으면 건너뜀
- 텔레메트리: 확장 개인정보 문서 기준 애널리틱스·텔레메트리가 없어 끌 것이 없음
- 웹사이트·앱을 `opencli <사이트> <명령>`으로 다루는 CLI. OpenClaw가 명령으로 실행함 (브라우저를 직접 클릭하는 것보다 모델 호출이 적음)
- 처음 설치 후 한 번: OpenCLIApp을 열고 System 화면에서 `opencli` 명령을 설치한 뒤 Setup을 다시 실행 (앱이 명령줄 설치 옵션을 제공하지 않음)
- 크롬 확장: 로그인된 크롬을 쓰는 명령에는 [OpenCLI Browser Bridge](https://chromewebstore.google.com/detail/opencli/ildkmabpimmkaediidaifkhjpohdnifk)가 필요함 (없으면 Setup이 경고만 표시)
- 에이전트 스킬: 앱이 `~\.agents\skills\opencli-*`에 설치·관리하고, OpenClaw가 이 폴더를 읽음. `opencli-browser` 스킬은 `~\.agents\skills\opencli-browser\SKILL.md`에 있어야 하며, 없으면 `opencli skills add opencli-browser`로 설치
- 업데이트: OpenCLIApp 트레이 메뉴 (`opencli doctor`의 `npm install -g` 안내는 npm 설치용이라 따르지 않음)
- 상태 확인: `opencli doctor` (데몬, 확장 연결)


### agent-browser

- Setup: [scripts/setup-agent-browser.ps1](scripts/setup-agent-browser.ps1) (Vercel Labs의 브라우저 자동화 CLI와 에이전트 스킬 설치. 에이전트 설치가 끝난 뒤 실행)
  - CLI: `npm install -g agent-browser@latest`, 이어서 `agent-browser install`로 Chrome for Testing 다운로드 (이미 받았으면 건너뜀). Node.js가 없으면 실패로 안내 (setup-nodejs 먼저 실행)
  - 스킬: OpenCode·Kilo가 같이 읽는 `~\.agents\skills`와 OpenClaw `~\.openclaw\skills`에 `npx skills add vercel-labs/agent-browser`로 설치. Claude Code는 플러그인 `agent-browser@agent-browser`로 설치
  - 다시 실행 시: CLI와 각 에이전트의 스킬이 모두 있으면 건너뜀. 빠진 것만 설치
- 텔레메트리: 텔레메트리가 없어 끌 것이 없음
  - 업데이트: `npm i -g agent-browser@latest` 후 `agent-browser install`, 스킬은 `npx skills update -g`, Claude Code는 `claude plugin update agent-browser@agent-browser`


<!-- ### Codyssey 프록시 -->
<!--  -->
<!-- - Setup: [scripts/setup-codyssey-proxy.ps1](scripts/setup-codyssey-proxy.ps1) (Codyssey 게이트웨이 앞단의 통합 프록시, `~/.codyssey-proxy/`에 설치) -->
<!--   - Vaultwarden의 `CODYSSEY_OPENAI_API_KEY` 항목이 없거나 비어 있으면 건너뜀 (Anthropic 키는 proxy에서 사용하지 않음) -->
<!--   - Python이 없으면 건너뜀 (setup-python 먼저 실행) -->
<!--   - `tools/codyssey/codyssey-proxy`를 pip으로 editable 설치, `~/.codyssey-proxy/.env` 작성, 자동 시작(Startup 폴더) 등록, 프록시 즉시 실행 -->
<!--   - `~/.claude/settings.json`의 `env`를 프록시 주소(`http://localhost:8082`)와 모델명으로 갱신 -->
<!--   - 재실행 시: 프록시가 이미 실행 중이고 설정이 모두 같으면 건너뜀 -->
<!--  -->
### Reason Network

- Setup: [generic-windows/scripts/setup-reason-network.ps1](../generic-windows/scripts/setup-reason-network.ps1) (공식 설치 스크립트 [install.ps1](https://reasonmachines.com/network/install.ps1), [공식 문서](https://docs.reason.bot/docs/network). Reason CLI를 사용자 단위로 설치하고 `reason network`를 실행해 브라우저에서 로그인·네트워크 생성/참여. 설치된 에이전트에 Reason Network MCP를 등록)

```powershell
irm https://reasonmachines.com/network/install.ps1 | iex
```
- 원격 MCP 전환 시험 (2026-12-25): desktop 에이전트가 desktop 데몬 대신 oracle을 거쳐 붙도록 opencode 등록을 원격 MCP(`https://mcp.reason.bot/mcp`)로 바꿔 OAuth 로그인까지 마쳤으나, opencode v2.6.6이 도구 목록 응답 형식(`resultType` 누락)을 거부해 연결 실패. 로컬 등록으로 되돌린 뒤에도 같은 오류가 나와, 원격·로컬 모두 opencode 쪽 프로토콜 호환 문제로 보임. 설정은 시험 전 백업으로 복원함
  - Reason CLI가 직접 등록하는 에이전트: Claude Code, Codex, Cursor, Gemini CLI, Copilot CLI, OpenCode, Pi
  - 이 스크립트가 등록하는 에이전트: Kilo Code(`~\.config\kilo\kilo.jsonc`의 `mcp`), Cline CLI(`~\.cline\data\settings\cline_mcp_settings.json`의 `mcpServers`), Devin CLI(`%APPDATA%\devin\mcp_config.json`의 `mcpServers`), OpenClaw(`openclaw mcp add`로 `~\.openclaw\openclaw.json`의 `mcp.servers`). 설치되지 않은 에이전트는 건너뜀
  - 다시 실행 시: 설치·로그인은 `reason.exe`가 있고 `~\.reason\network`가 있으며 계정이 로그인 상태면 건너뜀 (`reason logout` 후에는 재실행됨). 사용자 PATH에 `Reason\bin`이 빠졌으면 그 부분도 고치고, 에이전트 MCP 등록은 매번 확인해 빠진 항목만 추가하고, `REASON_NETWORK_AGENT`가 없는 예전 항목은 갱신함
- 텔레메트리: Reason CLI가 일일 사용량 집계를 기본으로 보고함. 사용자 환경 변수 `DO_NOT_TRACK=1`로 집계가 로컬에만 남게 함
  - 첫 실행 시 브라우저 로그인이 필요함. 로그인하지 않으면 sign-in 링크가 출력되고 완료될 때까지 대기함
  - NO_PROXY 등 상속된 프록시 환경 변수는 이 단계에서만 해제함
  - 업데이트: Reason Network의 백그라운드 프로세스가 약 하루에 한 번 CLI를 자동 업데이트함

### fastsh

- Setup: [scripts/setup-fastsh.ps1](scripts/setup-fastsh.ps1) ([fastsh](https://github.com/QwinkleTee/fastsh) 최신 릴리스를 SHA256SUMS.txt로 검증해 설치하고, 설치된 에이전트에 MCP 서버(run, run_batch, session)만 등록. 규칙과 PreToolUse 훅은 넣지 않음)
  - 다시 실행 시: 최신 릴리스를 다시 받아 검증하고 등록을 갱신 (멱등, 새로 설치된 에이전트도 등록)
  - 텔레메트리: 외부 전송 없음 (소스 확인), 대시보드는 localhost에서만 들음

### graphify

- Setup: [scripts/setup-graphify.ps1](scripts/setup-graphify.ps1) ([graphify](https://github.com/Graphify-Labs/graphify)를 uv tool로 설치하고(PyPI 패키지명은 `graphifyy`, uv가 없으면 공식 standalone installer로 `~/.local/bin`에 함께 설치), `graphify install --platform <이름>`으로 감지된 에이전트 전체에 스킬을 등록. 에이전트 설치 뒤에 실행)
  - 다시 실행 시: `graphify` 명령이 있으면 설치는 건너뛰고 스킬 등록만 다시 맞춤
- 텔레메트리: 텔레메트리가 없음. 로컬 질의 로그(`~/.cache/graphify-queries.log`)는 사용자 환경 변수 `GRAPHIFY_QUERY_LOG_DISABLE=1`로 끔
- 코드베이스를 지식 그래프로 바꿔 에이전트가 grep 대신 그래프에 질의하게 하는 도구. 코드 추출은 로컬에서 하고 LLM·API 키가 필요 없음
- 사용법: `graphify update <프로젝트 폴더>`로 그래프를 만들고, 에이전트에서는 `/graphify .`로 질의
- 산출물: 대상 폴더의 `graphify-out/` 아래 `graph.json`(노드·연결 데이터), `GRAPH_REPORT.md`(보고서), `graph.html`(브라우저 시각화)
- 업데이트: `uv tool upgrade graphifyy` 후 이 단계를 다시 실행해 스킬 갱신

### MarkItDown

- Setup: [scripts/setup-markitdown.ps1](scripts/setup-markitdown.ps1) ([MarkItDown](https://github.com/microsoft/markitdown)을 uv tool로 설치하고(PyPI `markitdown[pdf,docx,pptx,xlsx]==0.1.10`, uv가 없으면 공식 standalone installer로 `~/.local/bin`에 함께 설치), PDF·오피스 문서를 마크다운으로 바꿔 에이전트에 읽히는 용도. `[all]`은 Azure·음성·유튜브 외부 연동이 함께 들어와 쓰지 않음)
  - 다시 실행 시: `markitdown` 명령이 있고 버전이 0.1.10이며 `ORT_DISABLE_TELEMETRY=1`이면 건너뜀. 빠진 부분만 복구
- 텔레메트리: MarkItDown 자체에는 없음. 의존성 magika가 쓰는 ONNX Runtime 텔레메트리가 기본 켜짐이라 사용자 환경 변수 `ORT_DISABLE_TELEMETRY=1`로 끔 (새 터미널부터 적용)
- 사용법: `markitdown <문서> -o <출력.md>`로 바꾼 뒤 마크다운을 에이전트에 줌
- 한계: HWP 미지원. 스캔본 PDF는 글자를 읽지 못하고, 그림·그래프가 많은 문서는 원본 확인이 필요함

### reverse-api-engineer

- Setup: [scripts/setup-reverse-api-engineer.ps1](scripts/setup-reverse-api-engineer.ps1) ([reverse-api-engineer](https://github.com/kalil0321/reverse-api-engineer)를 uv tool로 설치하고(PyPI `reverse-api-engineer==0.20.0`, uv가 없으면 공식 standalone installer로 `~/.local/bin`에 함께 설치), API 없는 웹사이트를 탐색해 API 클라이언트 코드를 만드는 용도. 설정 템플릿·실행 래퍼는 [tools/reverse-api-engineer](../../tools/reverse-api-engineer/README.md)에 둠)
  - 다시 실행 시: `reverse-api-engineer` 명령이 있고 버전이 0.20.0이며 보장값(아래)이 설정에 있으면 건너뜀. 빠진 부분만 복구
  - 보장값: `sdk=opencode`(무료 OpenCode 경로, 모델 `big-pickle`), `hide_credentials=true`(쿠키·토큰을 모델에게 가림), `agent_provider=chrome-mcp`, `output_language=python`. 템플릿은 `tools/reverse-api-engineer/config.json`
- 데이터 위치: 저장소 밖 `~/.reverse-api/`만 사용. 기록(HAR)과 생성 클라이언트 `.env`에 쿠키·토큰이 평문으로 남아 공개 저장소 안에 두지 않음. 다룬 뒤에는 `reverse-api-engineer purge`로 기록 삭제
- 텔레메트리: 자체 코드에 없음(2026-12-29 격리 실측). 모델 호출은 설정한 에이전트 쪽으로 나감
- 에이전트 스킬: `npx skills add kalil0321/reverse-api-engineer -g`로 전역(`~/.agents/skills/reverse-api-engineer`)에 함께 설치. 설치기 텔레메트리는 `DISABLE_TELEMETRY=1`·`DO_NOT_TRACK=1`로 끔
- 사용법: `reverse-api-engineer agent --headless -u <url> -p "<원하는 것>"` 또는 `tools\reverse-api-engineer\rae.ps1` 래퍼. 실제 탐색에는 Node.js/npx와 Chrome 필요
- 한계: 실제 탐색·클라이언트 생성은 미확인(설치·dry-run까지 실측). 자격증명 가리기는 스크린샷·도구 오류로 새어 나갈 수 있음



### Obsidian

- Setup: [scripts/setup-obsidian.ps1](scripts/setup-obsidian.ps1) (desktop 전용. [Obsidian](https://obsidian.md) 앱을 공식 GitHub 릴리스([obsidian-releases](https://github.com/obsidianmd/obsidian-releases))의 per-user EXE로 설치하고, 공식 스킬 묶음 [obsidian-skills](https://github.com/obsidianmd/obsidian-skills)를 `npx skills add obsidianmd/obsidian-skills -g -a '*'`로 에이전트 전체에 설치. Node.js 설치 뒤에 실행)
  - 다시 실행 시: 앱과 스킬 7개가 모두 있으면 건너뜀. 일부만 있으면 빠진 부분만 처리
- 텔레메트리: 앱은 텔레메트리를 수집하지 않음. 설치 도구 `npx skills`의 익명 사용 데이터 전송은 `DISABLE_TELEMETRY=1`로 끄고 실행
- 마크다운 메모 앱. 메모는 내 컴퓨터 폴더에 `.md` 파일로 저장되고, 이 폴더를 볼트(vault)라고 함. 볼트(vault)는 설치 단계에서 만들지 않으므로 첫 실행 때 직접 만들어야 함
- 스킬 7개: defuddle, json-canvas, knap, obsidian-bases, obsidian-cli, obsidian-headless, obsidian-markdown
- `obsidian` CLI는 앱이 실행 중일 때만 동작함. obsidian-markdown, obsidian-bases, json-canvas 스킬은 파일 문법 안내라 앱 없이 바로 쓸 수 있음
- 업데이트: 앱은 자체 업데이트. 스킬은 `~/.agents/skills` 아래 스킬 폴더 중 하나를 지우고 이 단계를 다시 실행


### Discord

- Setup: [scripts/setup-discord.ps1](scripts/setup-discord.ps1) (desktop 전용. [Discord](https://discord.com) 앱을 공식 배포 경로(`discord.com`)의 설치 파일로 사용자 단위 설치하고 코드 서명을 확인함. 계정 가입·로그인은 사용자가 함)
  - 다시 실행 시: `%LOCALAPPDATA%\Discord` 아래 `Discord.exe`가 있고 자동 실행 항목이 없으면 건너뜀. 자동 실행(HKCU Run `Discord`) 항목이 있으면 제거함
  - 상태만 확인: `setup-discord.ps1 -CheckOnly`는 설치·변경 없이 설치와 자동 실행 상태만 보고함
- 에이전트 단체채팅 봇 브리지는 [`tools/silent-tray/agent-bridge/discord/`](../../tools/silent-tray/agent-bridge/discord/README.md)에 있음. 봇 생성·토큰·초대·허용 목록 설정 순서는 그 README를 봄
- Copilot CLI 봇: `agent-bridge`의 `copilot` 프로필로 추가하며, 앱·토큰 등록 전에는 offline이다. 멘션·답글·DM에만 응답하고 `MESSAGE_CONTENT` 인텐트는 켜지 않는다. 설정 순서는 그 README의 "Copilot 추가 (멘션 전용)"을 따름
- 업데이트: 앱은 자체 업데이트함


### Aside

- Setup: [scripts/setup-aside.ps1](scripts/setup-aside.ps1) (desktop 전용. [Aside](https://aside.com) AI 브라우저를 공식 다운로드 API(`aside.com`)의 설치 파일로 설치하고 코드 서명을 확인함. CLI도 함께 설치하고 Aside 개선 돕기(analytics)는 끄며, 기본 목록에 없는 DuckDuckGo 검색엔진을 추가함(Aside가 켜져 있으면 건너뜀). 계정 가입·로그인은 사용자가 함)
  - 다시 실행 시: `Aside.exe`가 있으면 건너뜀
  - 상태만 확인: `setup-aside.ps1 -CheckOnly`는 설치·변경 없이 설치 상태만 보고함
- 브라우저 잡일을 Aside 에이전트에게 넘기면 Muse 토큰 대신 Aside 크레딧을 씀. 무료 플랜은 주 125크레딧이고 작업당 소모는 공식 수치 비공개
- CLI는 `aside` 명령으로 쓰고, MCP는 `aside mcp`로 연결함. 에이전트용 `aside-browser` 스킬도 함께 설치함
- 업데이트: 앱은 자체 업데이트함

### PhoneBox Server (폰 대시보드 서버)

- Setup: [scripts/setup-phonebox-server.ps1](scripts/setup-phonebox-server.ps1) (공식 설치 스크립트 `ersinkoc/phonebox`를 일반 사용자 권한으로 실행해 설치하고 `config.json`의 `lan.enabled=true`, 날씨 위례, ping 비움, provider `nous`를 보장. 방화벽 규칙 `PhoneBox LAN`(TCP 8766, LocalSubnet)과 포트 예약 8765-8766을 함께 잡음. 폰 페어링은 하지 않음)
  - 다시 실행 시: `PhoneBoxAgent.exe`, `lan.enabled=true`, 날씨·ping·provider 설정, 방화벽 규칙과 포트 예약이 모두 있으면 건너뜀. 일부만 있으면 빠진 부분만 처리
- 설정 페이지: `http://localhost:8765`. 기기 페어링은 설정 페이지에서 함
- 공식 설치 스크립트는 관리자 권한 실행을 거부하므로, 모듈이 제한된 예약 작업으로 일반 권한에서 실행함
- 설정 백업: [phonebox/config.json](phonebox/config.json) (토큰·페어링 정보 제거). 설치·재실행 때 모듈이 이 백업의 페이지 구성·표시 설정·날씨·ping·provider를 현재 설정에 적용하고, 토큰과 페어링 정보는 건드리지 않음


### PhoneBox NAS Tunnel (NAS PhoneBox 관리자 페이지 터널)

- Setup: [scripts/setup-phonebox-nas-tunnel.ps1](scripts/setup-phonebox-nas-tunnel.ps1) (NAS PhoneBox 관리자 페이지를 `http://localhost:8770`으로 열 수 있게 SSH 터널 예약 작업 `PhoneBox NAS Tunnel`을 보장. 재연결 래퍼 [scripts/run-phonebox-nas-tunnel.ps1](scripts/run-phonebox-nas-tunnel.ps1)가 `ssh.exe -N -L 8770:127.0.0.1:8770 silent_nas`를 돌리고, ssh가 끝나면 5초 뒤 다시 띄움. conhost가 자식 종료 코드를 버려 작업 스케줄러 재시작이 걸리지 않으므로 래퍼가 대신 복구함. 로그인 시 시작, 창 없음, 종료 기록은 `%LOCALAPPDATA%\silent-sdk\phonebox-nas-tunnel.log`)
  - 다시 실행 시: 예약 작업 설정(실행 파일·래퍼 인자·로그인 트리거·재시작), 실행 상태, `127.0.0.1:8770` 수신과 `http://localhost:8770` 응답 200이 모두 있으면 건너뜀. 일부만 있으면 빠진 부분만 복구
- 전제: `~/.ssh/config`에 `Host silent_nas`가 있어야 함. 없으면 모듈이 오류로 멈추고 NAS 접속 정보는 만들지 않음
- NAS 쪽 PhoneBox 관리자 포트는 8770이며 NAS localhost에서만 받으므로, 내부망 주소로 직접 열지 않고 이 터널로만 엶


### Win-CodexBar + Nous 사용량 카드

- Setup: [scripts/setup-win-codexbar.ps1](scripts/setup-win-codexbar.ps1) ([Win-CodexBar](https://github.com/nesszer/Win-CodexBar)의 최신 공식 GitHub 릴리스 설치 파일을 SHA-256 확인 후 `%LOCALAPPDATA%\Programs\CodexBar`에 설치. `HERMES_HOME`을 `%LOCALAPPDATA%\hermes`로 설정하고 Win-CodexBar의 `nous` provider를 켠 뒤 PhoneBox의 AI 쿼터 위젯 providers 목록에 `nous` 추가)
  - 다시 실행 시: Win-CodexBar 실행 파일, 사용자 `HERMES_HOME`, Win-CodexBar `nous` provider 활성 상태, 기존 PhoneBox AI 쿼터 위젯의 유효 providers 목록(위젯 값이 없으면 전역 `codexBar.providers`)에 `nous`가 모두 있으면 건너뜀. 빠진 부분만 복구
- PhoneBox 설정을 바꿀 때는 변경 대상 provider 목록만 `config.json.ai-quotas-backup-<시각>.json`으로 백업함. API 키나 토큰은 백업에 포함하지 않음
- `HERMES_HOME`은 새 터미널과 앱부터 적용됨


### Slack Hermes (Hermes 봇 Slack 연결)

  - 다시 실행 시: 예약 작업 설정과 자동 compact 작업, 게이트웨이 실행 상태, `.env` 토큰 키 이름이 모두 맞고 Hermes 로그인 항목이 없으면 건너뜀. Hermes 업데이트가 로그인 항목을 되돌렸으면 백업하고 지움. Hermes 게이트웨이 런처가 없으면 건너뜀
- 채널에서 `/invite @Hermes_Bot`으로 봇을 초대해야 응답함

### Vaaya CLI

- Setup: [scripts/setup-vaaya-cli.ps1](scripts/setup-vaaya-cli.ps1) (Vaaya CLI 설치. 계정·API 키는 설정하지 않음)
  - 무료 LLM API: https://vaaya.ai/free-llm-api
  - 다시 실행 시: 이미 설치돼 있으면 건너뜀

### Happy CLI (아이폰 원격 제어)

- Setup: [scripts/setup-happy-cli.ps1](scripts/setup-happy-cli.ps1) (Happy CLI 설치, 로그인 시 데몬 자동시작 등록. 전체 셋업에서는 페어링을 건너뜀)
  - 페어링만 따로:

    ```powershell
    powershell -NoProfile -ExecutionPolicy Bypass -File "$HOME\silent_sdk\devices\desktop\scripts\setup-happy-cli.ps1" -PairOnly
    ```
  - 다시 실행 시: 이미 설치·페어링돼 있으면 건너뜀

### silent-tray (백그라운드 서비스 트레이 표시)

- Setup: [scripts/setup-silent-tray.ps1](scripts/setup-silent-tray.ps1) (로그온 때 자동 시작하는 백그라운드 서비스 상태를 트레이 신호등 점으로 표시. 예약 작업 `silent-tray`가 `tools/silent-tray/platform-windows/tray-status.ps1`을 창 없이 실행. 메뉴에 서비스별 포트 응답·실행 시간·마지막 종료 시각이 나오고 멈춘 항목은 클릭해 재시작)
  - 다시 실행 시: 예약 작업 설정과 실행 상태가 모두 있으면 건너뜀
- 검증 폴링 간격은 `tools/silent-tray/tray-config.json`의 `pollSeconds`(기본 60, 0이면 끔)로 바꿈
- 아이폰 모니터 페이지: 같은 와이파이 아이폰에서 서비스 목록을 보고 켜기/끄기 가능. 트레이 메뉴 `Copy iPhone monitor URL`로 토큰 포함 주소를 복사. 포트 8777, 방화벽은 같은 서브넷만 허용(셋업 모듈이 규칙 추가, 관리자 권한 필요)

### remote-mcp (원격 실행 브리지 상시 기동)

- Setup: [scripts/setup-pickle-remote-bridge.ps1](scripts/setup-pickle-remote-bridge.ps1) (예약 작업 `remote-bridge`를 등록·활성화해 로그온 때 `tools/silent-tray/remote-mcp/run.ps1`을 창 없이 실행. 실패하면 1분 간격으로 다시 시작)
  - 다시 실행 시: 예약 작업 설정·실행 상태·포트 수신이 모두 있으면 건너뜀. 수동 기동 프로세스가 포트를 잡고 있으면 중복 기동하지 않고 알림
- 재시작은 `tools/silent-tray/remote-mcp/restart-bridge.ps1` (분리 실행 뒤 예약 작업으로 다시 띄움)
- 방화벽 규칙과 `config.json`의 `host` 값은 이 셋업 범위 밖이라 장비에서 따로 맞춘다

### Codyssey Claude

- Setup: [scripts/setup-codyssey-claude.ps1](scripts/setup-codyssey-claude.ps1) (`~/.claude/settings.json`의 `env`를 Codyssey 공개 API로 설정: `ANTHROPIC_BASE_URL=https://copa.codyssey.kr`, `ANTHROPIC_MODEL=claude-opus-4-8`, `ANTHROPIC_SMALL_FAST_MODEL=claude-haiku-4`. 다른 키는 그대로 둠)
  - 기존 `ANTHROPIC_API_KEY`가 유효하면(HTTP 200) 다시 입력하지 않고, 없거나 무효(401/403)면 터미널에서 키를 입력받음 (화면에 표시되지 않음)
  - `ANTHROPIC_DEFAULT_*` 모델도 직접 API 모델(`claude-opus-4-8`, `claude-sonnet-4-5`, `claude-haiku-4`)로 맞춤
  - `~/.claude`가 없으면 건너뜀 (Claude Code 먼저 설치)
  - `setup-codyssey-proxy` 다음에 실행되어 프록시 설정을 직접 연결로 덮어씀 (프록시는 OpenAI 도구용으로 남음)
  - 다시 실행 시: 키가 유효하고 `env` 값이 모두 같으면 건너뜀

<!--
### FreeLLM API

- 전체 셋업에서 비활성화됨. FreeLLMAPI는 NAS에서 운영함

- Setup: 삭제된 `setup-freellm-api.ps1` (FreeLLM API Docker Compose 설치, `devices/desktop/docker/freellmapi`에 저장)
  - Docker Desktop이 없으면 건너뜀 (setup-docker 먼저 실행)
  - 저장소를 clone/update하고 `.env`에 `ENCRYPTION_KEY`를 생성 (값은 출력하지 않음)
  - `docker compose up -d`로 컨테이너 실행 후 `http://localhost:3001/api/ping` 준비 대기
  - 재실행 시: 이미 실행 중이면 건너뜀
  - 설치 후 수동 작업: 첫 계정 생성, 프로바이더 키 추가, 통합 키 복사, `FREELLMAPI_API_KEY` 설정, `npx freellmapi setup-claude --url http://localhost:3001 --dry-run` 확인 후 적용
-->

### OpenUltron

- 전체 셋업 마지막 단계로 실행됨. 음성 비서이며 두뇌는 NAS(ds218plus) OmniRoute의 Vaaya 모델을 씀 (2026-12-27 desktop에서 이전)
- 음성 처리 장치 (2026-12-26 실측): 한국어 패치 적용. 웨이크워드는 다국어 `tiny` CPU int8로 "울트론"을 감지하고, 음성 인식은 다국어 `base`를 GPU 우선으로 패치함 (셋업이 NVIDIA GPU가 있을 때 `nvidia-cublas-cu12` 약 600MB 설치, 시험 전사 실패 시 CPU 자동 복귀). GTX 1060에서 4.61초 음성 전사 CPU 0.763초에서 GPU 0.220초로 약 3.5배 빨랐음. 합성 한국어 문장 시험에서 웨이크워드 감지와 인식("울트롬, 오늘 날씨 어때? 계산기 열어줘.", GPU 0.284초)을 확인함. 음성 합성은 Edge 한국어 음성 `ko-KR-InJoonNeural`이라 로컬 GPU를 쓰지 않음
- Setup: [scripts/setup-openultron.ps1](scripts/setup-openultron.ps1) ([OpenUltron](https://github.com/codeWithNitish01/OpenUltron)을 `%USERPROFILE%\OpenUltron`에 받고 검증한 커밋으로 고정, `uv sync`와 frontend `npm install`까지 재현)
  - git·uv·node·npx가 없으면 건너뜀 (앞 단계 먼저 실행)
  - 두뇌 연결 설정은 `%USERPROFILE%\.openjarvis\cloud-keys.env`에 보장함 (provider·주소·모델 고정값, API 키는 기존 값 유지하고 비어 있으면 OmniRoute 발급 키로 채움)
  - 서버 예약 작업 `OpenUltron Server`는 트리거 없이 등록만 함. 자동 시작은 기본 꺼짐이며 수동으로 시작하거나 `Start Ultron.cmd`로 orb·트레이 앱을 켬. 서버는 사용자 세션(`Interactive`)에서 실행함. 앱·웹 열기와 창 찾기가 실제 화면에서 동작해야 하기 때문이며, 로그인 전에는 시작되지 않음
  - 셋업이 서버를 켜거나 끄지 않음. 주소는 `http://127.0.0.1:8000`으로 desktop 안에서만 열림
  - 텔레메트리 upstream 전송은 꺼져 있고 로컬 기록만 남음
  - 기존 시험 설치(`silent_sdk\tmp\OpenUltron`, 예약 작업 `OpenUltron Test Server`)는 모듈이 건드리지 않음. 새 설치로 옮길 때 수동으로 정리
### GLaSSIST (HA 음성 위성)

- 구성: 음성·오버레이·알람 소리를 모두 GLaSSIST가 맡습니다. 3.14.0부터 ESPHome 모드에서 `media_player` 엔티티를 노출해 Assist Tools 알람 소리를 직접 냅니다. 파이프라인은 `FreeLLMAPI + ElevenLabs`입니다.
- Setup: [scripts/setup-glassist.ps1](scripts/setup-glassist.ps1) (GLaSSIST 3.14.0을 `%LOCALAPPDATA%\GLaSSIST`에 조용히 설치하고 ESPHome 모드 포트 6054, 애니메이션 포트 8766, 웨이크워드 `ok_nabu`, 업데이트 확인 OFF를 보장합니다. 방화벽 규칙 `GLaSSIST ESPHome 6054`와 로그인 자동 시작(HKCU Run)도 보장합니다)
  - 다시 실행 시: 설치 버전·설정이 같으면 건너뜁니다. 버전이 목표보다 낮으면 조용히 업그레이드하고, 실행 중이었으면 앱을 다시 띄웁니다(SSH 세션에서는 띄우지 않음). `.env`의 보장 키만 맞추고 토큰 등 나머지는 그대로 둡니다
  - 상태만 확인: `setup-glassist.ps1 -CheckOnly`
  - 텔레메트리·광고는 없고, 업데이트 확인은 `HA_UPDATE_CHECK=false`로 끕니다
- HA 쪽 등록(ESPHome 기기 추가, 파이프라인 지정, Assist Tools 플레이어 지정)은 HA 화면에서 한 번 해야 합니다.

### Windows Skydive (컴퓨터 제어 MCP)

- 설치: `setup-skydive.ps1`이 고정 버전 v0.2.3을 해시 검증해 `%USERPROFILE%\Skydive`에 설치하고, Tailscale 어댑터 GUID를 조회해 `settings.json` 바인딩(포트 8766)을 보장한다. 재실행 시 SKIP한다.
- 실행: 로그온 자동 시작(HKCU Run 키)을 보장하며, 앱이 켜지면 저장된 설정으로 서버가 시작된다. Esc로 서버를 멈출 수 있다.
- 접속: Tailscale 주소의 `/mcp`에 Bearer 토큰 인증으로 붙는다. 토큰은 `%LOCALAPPDATA%\GUI-Owl-MCP\hermes-token.txt`에 자동 생성되며 저장소에 넣지 않는다.
- 용도: 에이전트가 화면 스크린샷을 보고 승인 시 클릭·입력한다. 활동 로그는 로컬에만 남는다.

### 텔레그램 알림

- Setup: [scripts/notify-telegram.ps1](scripts/notify-telegram.ps1) (공용 [`tools/silent-tray/agent-bridge/telegram/telegram_bridge.py`](../../tools/silent-tray/agent-bridge/telegram/README.md) `--send` 래퍼)
  - 메시지 형식: `[<호스트>][<에이전트>] <내용>` (4096자를 넘으면 자름)
  - 설정: 우선순위 ① Bitwarden 항목 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (`tools/bw-session`) → ② `.env` 파일
  - `getUpdates` 폴링은 `silent-oracle-1` 1곳에서만 실행 (중복 폴링 시 409 충돌)
  - 전송에 실패해도 경고만 남기고 종료 코드 0을 돌려줌 (알림이 작업을 막지 않게)
  - 다시 실행 시: 해당 없음 (보낼 때마다 실행)

```powershell
.\scripts\notify-telegram.ps1 -Text "setup finished" -Agent opencode
```


</details>

## 애드온 등록 대상 정본

애드온 모듈이 어느 에이전트에 등록하는지의 정본 표다. 모듈을 고칠 때 이 표와 맞추고, 대상을 바꿀 때는 표를 먼저 고친다. 감지는 설정 폴더가 아니라 실행 파일 존재 기준이다(`scripts/lib-agent-detect.ps1`). 설정 폴더만 있고 실행 파일이 없으면 등록을 건너뛰고 경고를 남긴다.

| 애드온 | 등록 대상 | 비고 |
| --- | --- | --- |
| Superpowers·Anthropic 스킬 | Claude Code, OpenCode, Kilo, Devin CLI, OpenClaw | Devin CLI는 플러그인이 없고 공용 `~/.agents/skills`를 읽어 그 폴더에 설치 (skills CLI의 devin 대상은 Windows에서 안 읽는 `~/.config/devin/skills`에 씀) |
| Ponytail | Claude Code, OpenCode, Kilo, OpenClaw | Devin용 플러그인이 없고 skills CLI 설치 경로는 확인되지 않아 제외 |
| Arena 스킬 | Junie CLI | 전역 `~/.junie/skills/arena`; 원본 실행부는 Claude Code Agent 도구에 의존 |
| Humanizer·korean-humanizer·find-skills | 전역 `~/.agents/skills` | 에이전트별 등록 없음. 공용 스킬 폴더를 읽는 에이전트(Devin CLI 포함)가 사용 |
| Claude Code Setup | Claude Code | Claude Code 전용 플러그인 |
| Chrome DevTools·Context7·Playwright MCP | Claude Code, OpenCode, Codex, Gemini CLI, Kilo, Devin CLI, OpenClaw | Devin CLI는 `%APPDATA%\devin\mcp_config.json`의 `mcpServers`에 직접 추가. Cline·Antigravity·Kiro·Freebuff·Hermes·Junie는 MCP 등록 경로를 공식 문서로 확인하기 전에는 제외 |
| REA | REA CLI가 감지하는 에이전트 전체 | 감지·등록을 REA CLI에 위임 (`rea setup --all-detected`) |
| graphify | Claude Code, Codex, OpenCode, Kilo, Gemini CLI, Antigravity CLI, Cursor, Copilot, 공용 agents | graphify가 지원하는 hermes·kiro 플랫폼은 대상 확대라 별도 결정 후 추가 |
| Obsidian | 앱 설치 + 전역 스킬 (`-a '*'`) | 에이전트별 등록 없음 |
| agent-browser | OpenCode·OpenClaw 스킬, Claude Code 플러그인 | Kilo·Devin CLI는 공용 스킬 폴더(`~/.agents/skills`)를 읽어 별도 등록 없음 |
| OpenCLI | 없음 | 도구 설치만. 스킬 파일이 없으면 경고 |
| Reason Network | Reason CLI 자체 등록 + Kilo, Cline CLI, Devin CLI, OpenClaw | 자체 등록 대상은 Reason CLI가 정함. Devin CLI는 `%APPDATA%\devin\mcp_config.json`의 `mcpServers`에 직접 추가 |

## 백업 대상

- `~\.ssh\` (`C:\Users\<사용자>\.ssh\`): 장비 접속용 ssh 키(`id_rsa`, `id_rsa.pub`, `id_rsa.putty.pub`, `id_rsa.ppk`), 장비별 접속 설정(`config`), 장비 서버 키 목록(`known_hosts`)
  - 개인 키가 들어 있으므로 암호화된 위치에만 백업하고, 이 저장소에는 올리지 말 것
- `devices\desktop\.env` (전체 Setup 기준 `C:\silent_sdk\devices\desktop\.env`): Vaultwarden 서버 주소 `VAULTWARDEN_URL` ([.env.example](.env.example) 참고). API 키와 원격 OpenClaw Gateway 설정은 Vaultwarden 항목으로 관리
  - git에 올라가지 않으므로 직접 백업하고, 위와 같이 암호화된 위치에만 둘 것
- `%USERPROFILE%\.openjarvis\cloud-keys.env`: OpenUltron 두뇌 연결 설정과 API 키. 셋업 모듈이 provider·주소·모델은 다시 보장하지만 API 키는 OmniRoute 발급 키가 없으면 직접 채워야 함
  - git에 올라가지 않으므로 직접 백업하고, 암호화된 위치에만 둘 것

- `setup-headless-duckapi.ps1`: 셋업 스크립트
