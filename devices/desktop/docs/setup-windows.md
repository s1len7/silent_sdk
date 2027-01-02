# 1. Windows 기본 설정 · 유틸리티 (23개 항목)

> `devices/desktop/README.md`에서 분리한 셋업 상세 문서입니다. 전체 설치·공통 안내는 [README.md](../README.md), 문서 목록은 [README.md](README.md)를 봅니다.

## hostname 설정

- Setup: [scripts/setup-hostname.ps1](../scripts/setup-hostname.ps1) (새 hostname을 물어봄, 엔터를 누르면 기본값 `silent-desktop`, 적용 후 재부팅)
  - 전체 Setup 맨 처음에 물어보므로 이후 단계는 입력 없이 진행됨
  - hostname 규칙: 1~15자 영문·숫자·하이픈, 숫자만은 안 됨, 하이픈으로 시작·끝나면 안 됨
  - 다시 실행 시: 고른 hostname이 지금 hostname과 같거나, 변경 후 재부팅 대기 중이면 건너뜀


## 시간 동기화

- Setup: [../generic-windows/scripts/setup-time-sync.ps1](../../generic-windows/scripts/setup-time-sync.ps1) (Windows 시간 서비스(W32Time)로 인터넷 시간 서버(`time.windows.com`)와 동기화, 즉시 다시 동기화)
  - 다시 실행 시: 서비스가 실행 중이고 자동 시작, NTP 방식, 시간 서버 설정, NTP 클라이언트가 모두 켜져 있고 최근 24시간 안에 동기화 기록이 있으면 건너뜀. 빠진 설정만 복구하고 다시 동기화
  - 관리자 권한 없이 실행하면 현재 상태만 출력하고 건너뜀


## Windows 업데이트

- Setup: [scripts/setup-windows-update.ps1](../scripts/setup-windows-update.ps1) (드라이버 포함 모든 업데이트 설치, Windows 내장 업데이트 API 사용)
  - 기능 업데이트(Windows 버전 변경)와 사용자 입력이 필요한 업데이트는 제외
  - 업데이트를 하나씩 받고 설치하며 진행 막대와 `[3/25]` 같은 진행 줄을 보여줌
  - 업데이트 하나가 오래 걸려도 1분마다 `still working ... (경과 시간)` 줄을 남겨 멈추지 않았음을 알 수 있음 (로그에도 기록)
  - 자동으로 재부팅하지 않음. 재부팅이 필요하면 재부팅 후 전체 Setup을 다시 실행해 남은 업데이트 설치
  - 다시 실행 시: 설치할 업데이트가 없거나, 이전 업데이트의 재부팅이 대기 중이면 건너뜀


## 원격 데스크톱 켬

- Setup: [../generic-windows/scripts/setup-rdp.ps1](../../generic-windows/scripts/setup-rdp.ps1) (Windows 공통 스크립트, 원격 데스크톱 켬, NLA 사용, 방화벽 3389 허용)
  - 다시 실행 시: 원격 데스크톱 허용, NLA, 방화벽 규칙이 모두 켜져 있으면 건너뜀
  - Windows Home 에디션은 원격 데스크톱 호스트를 지원하지 않아 건너뜀
  - 접속하려면 로그인 계정에 비밀번호가 있어야 함


## 한국어 언어

- Setup: [../generic-windows/scripts/setup-korean-language.ps1](../../generic-windows/scripts/setup-korean-language.ps1) (Windows 공통 스크립트, 표시 언어가 한국어가 아니면 한국어 언어팩을 설치해 표시 언어를 한국어로 바꾸고, 입력 언어에 한국어가 없으면 한국어 입력을 추가)
  - Windows 10 20H2 이상과 Windows 11은 Install-Language, 그보다 오래된 Windows 10은 Language.Basic 기능으로 설치. 언어팩 다운로드는 보통 5~15분 걸려 진행 시간을 15초마다 출력
  - 언어팩 설치는 관리자 권한이 있을 때만 적용하고, 없으면 입력만 적용한 뒤 건너뜀. Home Single Language 에디션은 표시 언어를 바꿀 수 없어 입력만 적용
  - 표시 언어 변경은 로그아웃 후 다시 로그인해야 적용됨
  - 다시 실행 시: 표시 언어가 이미 한국어이고 입력 언어에 한국어가 있으면 건너뜀. 하나만 돼 있으면 빠진 부분만 적용


## 바탕화면 아이콘

- Setup: [../generic-windows/scripts/setup-desktop-icons.ps1](../../generic-windows/scripts/setup-desktop-icons.ps1) (내 PC, 사용자 폴더, 네트워크, 제어판, 휴지통 아이콘 표시, 현재 사용자)
  - 설정 > 개인 설정 > 테마 > 바탕 화면 아이콘 설정과 같은 값
  - 바탕화면에서 F5(새로 고침)하거나 다시 로그인하면 보임
  - 다시 실행 시: 다섯 아이콘이 모두 표시로 설정돼 있으면 건너뜀


## 탐색기 시작 위치

- Setup: [../generic-windows/scripts/setup-explorer-startup.ps1](../../generic-windows/scripts/setup-explorer-startup.ps1) (탐색기 시작 위치를 내 PC/이 PC로 설정. 현재 사용자 HKCU만 변경해 관리자 권한 없이 동작하지만 전체 Setup은 관리자로 실행됨. 적용 후 탐색기 자동 재시작, 열린 탐색기 창은 닫힘)
  - 변경 전 값은 로그에 남기고 백업은 하지 않음
  - 다시 실행 시: `LaunchTo`가 1이면 건너뜀


## 숨김 파일 및 폴더 표시

- Setup: [../generic-windows/scripts/setup-show-hidden-files.ps1](../../generic-windows/scripts/setup-show-hidden-files.ps1) (숨김 파일·폴더 표시. 현재 사용자 HKCU만 변경해 관리자 권한 없이 동작하지만 전체 Setup은 관리자로 실행됨. 적용 후 탐색기 자동 재시작, 열린 탐색기 창은 닫힘)
  - 변경 전 값은 로그에 남기고 백업은 하지 않음
  - 다시 실행 시: `HideFileEx`가 0이면 건너뜀


## 알려진 파일 형식 확장명 표시

- Setup: [../generic-windows/scripts/setup-show-file-extensions.ps1](../../generic-windows/scripts/setup-show-file-extensions.ps1) (알려진 파일 형식의 확장명 표시. 현재 사용자 HKCU만 변경해 관리자 권한 없이 동작하지만 전체 Setup은 관리자로 실행됨. 적용 후 탐색기 자동 재시작, 열린 탐색기 창은 닫힘)
  - 변경 전 값은 로그에 남기고 백업은 하지 않음
  - 다시 실행 시: `HideFileExt`가 0이면 건너뜀


## 탐색기에서 PowerShell·명령 프롬프트 열기

- Setup: [../generic-windows/scripts/setup-explorer-terminal-here.ps1](../../generic-windows/scripts/setup-explorer-terminal-here.ps1) (폴더·폴더 빈 곳·드라이브 오른쪽 버튼 메뉴에 "여기서 PowerShell 열기"와 "여기서 명령 프롬프트 열기" 추가. 윈도우 10·11 모두 동작. 현재 사용자 HKCU만 변경해 관리자 권한 없이 동작하지만 전체 Setup은 관리자로 실행됨. 탐색기를 재시작하지 않음)
  - 다시 실행 시: 두 메뉴 6곳이 모두 등록돼 있으면 건너뜀, 한쪽만 있으면 빠진 쪽만 복구
  - 원복: 아래 명령으로 넣은 키만 제거해 이전 상태로 되돌림

```powershell
& "$HOME\silent_sdk\devices\generic-windows\scripts\setup-explorer-terminal-here.ps1" -Remove
```


## 트레이 아이콘

- Setup: [scripts/setup-tray-icons.ps1](../scripts/setup-tray-icons.ps1) (전체 셋업에서는 `-All`로 가능한 모든 트레이 아이콘 표시. 블루투스 아이콘 포함. 단독 실행 시 블루투스, 하드웨어 안전하게 제거, NVIDIA Container만 표시)
  - 다시 실행 시: 이미 표시로 설정돼 있으면 건너뜀

## Google Chrome

- Setup: [scripts/setup-chrome.ps1](../scripts/setup-chrome.ps1) (엔터프라이즈 64-bit MSI 최신 버전, 무인 설치)
  - 다시 실행 시: Chrome이 설치돼 있으면 건너뜀 (업데이트는 Chrome이 직접 함)
- Setup: [scripts/setup-chrome-extensions.ps1](../scripts/setup-chrome-extensions.ps1) (uBlock Origin Lite 광고 차단 + SponsorBlock 협찬 구간 건너뛰기를 정책으로 강제 설치)
  - 다시 실행 시: 이미 등록돼 있으면 건너뜀


## PowerToys

- Setup: [scripts/setup-powertoys.ps1](../scripts/setup-powertoys.ps1) (최신 버전)
  - 다시 실행 시: 설치돼 있고 아래 설정이 모두 맞으면 건너뜀. 어긋난 설정만 고침
  - 설치 후 환영 창, 새로운 기능(What's new) 창을 띄우지 않음
  - 자동 시작 켜고 FancyZones·ZoomIt·Workspaces 활성화 (설정 파일 `settings.json`이라 PowerToys 설정에서 끌 수 있음)
  - 3번 모니터(Samsung U32J59x 세로 `2160×3840`) 배율 175%, FancyZones 2행 칸(첫 행 2열·둘째 행 1열, 행·열 비율 50/50, 간격 16) 보장. 모니터 식별값은 실행할 때 장비에서 읽어 공개 저장소에 적지 않음. 배율·비율·간격은 [scripts/powertoys.json](../scripts/powertoys.json)에서 바꿈
  - 배율은 레지스트리 저장값이 아니라 실제 표시 배율을 확인해 다를 때만 적용. 재부팅 때 Windows가 권장 배율로 되돌리는 경우가 있어, 로그온 30초 뒤 동기화만 다시 실행하는 예약 작업 `silent-powertoys-sync`(창·포커스 없음)를 등록함
  - Workspaces 작업 세트 `work-set`: Muse 3번 모니터 첫 행 왼쪽, 피클 첫 행 오른쪽, Visual Studio Code 3번 모니터 최대화. 이미 켜진 앱은 새로 켜지 않고 창만 제자리로 옮김. 세트 정의(앱 이름·앱 ID·좌표)는 [scripts/powertoys.json](../scripts/powertoys.json)의 `workspace` 절이 정본이고, 셋업이 PowerToys 내부 파일(`%LOCALAPPDATA%\Microsoft\PowerToys\Workspaces\workspaces.json`)과 바탕화면 바로가기 `작업 세트.lnk`로 동기화함. 모니터 구성·창 제목은 실행할 때 캡처해 채우므로 저장소에 적지 않음
  - 작업 세트 실행 방법: ① 바탕화면 바로가기 `작업 세트` 더블클릭(작업 표시줄·시작 메뉴 고정 가능) ② PowerToys 설정 → Workspaces → 세트 실행 버튼 ③ 커맨드 `PowerToys.WorkspacesCLI.exe launch --name work-set` (목록은 `list`) ④ 단축키는 Workspaces 자체에 없고, 바로가기 속성 → 바로 가기 키에 원하는 키(예: `Ctrl+Alt+W`)를 지정하면 됨. 다른 경로의 설정 파일을 파라미터로 넘겨 실행하는 방법은 없고, PowerToys는 내부 파일만 읽음


## WinGet

- Setup: [../generic-windows/scripts/setup-winget.ps1](../../generic-windows/scripts/setup-winget.ps1) (Windows 공통 스크립트, winget이 없거나 실행되지 않을 때 설치, LTSC/IoT처럼 Microsoft Store가 없는 환경용)
  - winget GitHub 릴리스의 설치 파일, 의존 패키지, 라이선스 파일로 PC 전체에 등록 (`Add-AppxProvisionedPackage -LicensePath`) 후 현재 사용자에 바로 연결
  - 라이선스 없이 설치하면 "관련 앱 라이선스를 찾을 수 없습니다" 오류로 winget이 실행되지 않음
  - 다시 실행 시: `winget --version`이 실행되면 건너뜀


## Mozilla Firefox

- Setup: [scripts/setup-firefox.ps1](../scripts/setup-firefox.ps1) (winget `Mozilla.Firefox` 최신 버전 무인 설치. muse-cli가 Firefox 프로필의 muse.ai 로그인을 읽는 용도)
  - 다시 실행 시: Firefox가 설치돼 있고 아래 정책이 적용돼 있으면 건너뜀. 설치만 돼 있으면 정책만 적용 (업데이트는 Firefox가 직접 함)
- 텔레메트리·광고: 설치 폴더 `distribution\policies.json` 정책으로 텔레메트리·스터디·기본 브라우저 에이전트·홈 화면 스폰서 콘텐츠를 끔
- 기본 브라우저는 바꾸지 않음. 처음 한 번 Firefox에서 muse.ai에 로그인한 뒤 `muse-cli auth export --browser firefox` 실행

## DuckDuckGo

- Setup: [scripts/setup-duckduckgo.ps1](../scripts/setup-duckduckgo.ps1) (winget `DuckDuckGo.DesktopBrowser` 최신 MSIX를 사용자 단위로 무인 설치. 앱을 열거나 로그인하지 않고 기본 브라우저도 바꾸지 않음)
  - 다시 실행 시: `DuckDuckGo.DesktopBrowser` 앱 패키지가 설치돼 있으면 건너뜀 (업데이트는 앱 자체에 맡김)
- 텔레메트리: [공식 도움말](https://duckduckgo.com/duckduckgo-help-pages/privacy/atb)이 익명 사용 통계 측정을, [크래시 리포트 안내](https://duckduckgo.com/duckduckgo-help-pages/r-legal/duckduckgo-preview-crash-report)가 익명 크래시 리포트 수집을 밝히지만, Windows 앱에서 이를 끄는 정책(ADMX)·레지스트리·CLI 플래그·설정 파일은 공개 문서에 없어 자동으로 바꾸지 않음. 앱 데이터는 MSIX `LocalState`의 `browser-v1.db`라 문서화되지 않은 DB는 직접 고치지 않음
- 초기 시작 크래시 리포트는 Microsoft Windows Error Reporting을 거치며 Windows 설정 > 개인 정보 및 보안 > 진단 및 피드백의 Windows 전체 설정임 (이 단계에서 바꾸지 않음)
- 첫 실행은 시작 메뉴에서 사용자가 함

## Microsoft PC Manager

- Setup: [scripts/setup-pcmanager.ps1](../scripts/setup-pcmanager.ps1) (winget으로 Store 앱 설치, winget은 위 WinGet 단계에서 준비)
  - 다시 실행 시: winget 목록에 PC Manager가 있으면 건너뜀. Windows 11과 Store가 없는 LTSC·IoT 에디션에서는 설치하지 않고 건너뜀


## Microsoft Solitaire Collection 제거

- Setup: [scripts/setup-remove-solitaire.ps1](../scripts/setup-remove-solitaire.ps1) (설치된 앱과 프로비저닝 패키지를 모두 제거, unattend.xml의 첫 로그인 제거가 먹지 않을 때를 대비)
  - 다시 실행 시: Solitaire가 설치돼 있지 않으면 건너뜀


## Microsoft Copilot 제거

- Setup: [scripts/setup-remove-copilot.ps1](../scripts/setup-remove-copilot.ps1) (Windows 10·11의 `Microsoft.Copilot` 앱과 프로비저닝 패키지를 모든 사용자에서 제거하고, 현재 사용자의 작업표시줄 Copilot 버튼(`ShowCopilotButton=0`)과 레거시 Windows Copilot(`TurnOffWindowsCopilot=1`)을 끔. Windows 11 unattend.xml의 첫 로그인 제거가 먹지 않을 때를 대비)
  - 다시 실행 시: `Microsoft.Copilot` 앱·프로비저닝 패키지가 없고 두 값이 모두 적용돼 있으면 건너뜀. 빠진 부분만 처리
  - Windows 11에서는 새 Copilot 앱을 패키지로 제거하고, `TurnOffWindowsCopilot`은 옛 통합 Copilot에만 적용됨 (Microsoft가 사용 중단 예고). Win11 24H2 이상에서는 새 앱에 듣지 않을 수 있음
  - 앱 제거는 설치된 사용자 전체에 적용되지만 버튼·정책 값은 현재 사용자(HKCU)에만 적용됨. 다시 로그인하거나 탐색기를 다시 시작해야 반영될 수 있음
  - Microsoft 365 Copilot과 Edge Copilot은 제거하지 않음. 업데이트나 Store로 다시 설치될 수 있으며 AppLocker 차단은 하지 않음


## Microsoft Bing 제거

- Setup: [scripts/setup-remove-bing.ps1](../scripts/setup-remove-bing.ps1) (Windows 10·11의 `Microsoft.BingSearch` 앱과 프로비저닝 패키지를 모든 사용자에서 제거. Windows 11 unattend.xml의 첫 로그인 제거가 먹지 않을 때를 대비)
  - 다시 실행 시: `Microsoft.BingSearch` 앱과 프로비저닝 패키지가 모두 없으면 건너뜀
  - Windows Search의 Bing 웹 검색 공급자 앱이라 제거하면 시작 메뉴·작업 표시줄 검색의 Bing 웹 결과가 빠짐 (로컬 검색은 유지)
  - 업데이트나 Store로 다시 설치될 수 있으며 AppLocker 차단은 하지 않음


## Sysinternals Suite

- Setup: [scripts/setup-sysinternals.ps1](../scripts/setup-sysinternals.ps1) (Program Files 설치, PATH 추가, EULA 자동 동의)
  - 다시 실행 시: 설치 폴더, PATH, EULA 동의가 모두 돼 있으면 건너뜀


## 자동 로그인

- Setup: [generic-windows/scripts/setup-autologon.ps1](../../generic-windows/scripts/setup-autologon.ps1) (공통 모듈. 현재 로그인한 계정, Sysinternals Autologon 사용, 다음 부팅부터 적용)
  - 다시 실행 시: 자동 로그인이 현재 계정으로 켜져 있으면 건너뜀
  - 실행 중 계정 비밀번호를 물음. 비밀번호가 맞는지 확인한 뒤 설정하고, 빈 값으로 Enter를 누르거나 입력할 수 없는 환경이면 건너뜀
  - 비밀번호는 레지스트리 평문이 아니라 암호화된 LSA secret으로 저장됨 (관리자는 복호화할 수 있음)
  - 로컬 계정만 지원 (Microsoft 계정, 도메인 계정은 건너뜀)
  - 부팅할 때 Shift를 누르고 있으면 한 번 건너뛸 수 있음. 끄려면 `Autologon64.exe`를 실행해 Disable

## 기본 오디오 출력 백업·복구

- Setup: [scripts/setup-audio.ps1](../scripts/setup-audio.ps1) (OpenUltron 단계가 기본 출력 장치를 바꿔놓지 않게 지킴. 장치 이름을 코드에 박지 않음)
  - OpenUltron 단계 바로 앞(`audio-backup`)에 지금 기본 출력 장치를 적어두고, 바로 뒤(`audio-restore`)에 적어둔 장치로 다시 돌려놓음. 그 단계가 가상 케이블 등을 기본으로 잡아도 끝나면 원래대로 돌아옴
  - 역할 3개(콘솔·멀티미디어·통신)를 각각 백업·복구하고, 복구 뒤 현재 기본 장치를 다시 읽어 확인함
  - 적어둔 장치가 그사이 사라졌거나 꺼져 있으면 그 역할은 건드리지 않고 로그만 남김
  - 시작할 때 이미 잘못 잡힌 상태면 그 상태를 지키는 것이라 고쳐주지는 않음
  - 다시 실행 시: 백업은 매번 새로 적고, 복구는 이미 원래 장치면 건너뜀
