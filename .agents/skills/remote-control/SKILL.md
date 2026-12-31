---
name: remote-control
description: TailRemote 원격제어를 점검·복구할 때 사용. 연결은 되는데 키 입력이 안 될 때, 잠금 화면·UAC에서 입력이 막힐 때, Remote Unlock 보조 서비스를 켤 때, 호스트가 Ready가 아닐 때, 방화벽 범위를 확인할 때. 화면 확인·브라우저 조작·데스크톱 자동화 도구(skydive, Windows-MCP, OpenCLI Browser, Chrome DevTools MCP, Playwright, agent-browser, Aside 등)를 고를 때도 사용.
metadata:
  author: silent
  origin: custom
---

# 원격제어 (TailRemote, silent 환경)

원격제어 호스트는 TailRemote다. desktop과 samsung-550xda가 `devices/generic-windows/scripts/setup-tailremote.ps1` 공통 모듈로 설치하고, Tailscale Serve HTTPS 7443과 내부망 Direct Network 7444를 모두 쓴다. 이 스킬은 진단 순서와 복구 절차만 쌓는다. 설치 자체는 모듈이 정본이다.

## 안전 경계

- Direct Network 공유 URL의 접속 코드와 `C:\ProgramData\TailRemote\settings.json`의 토큰을 로그·보고·채팅에 찍지 않는다. 상태 출력에 섞여 나오면 가리고 인용한다.
- 잠금 화면 PIN·비밀번호는 에이전트가 입력하지 않고, 사용자에게 알려 달라고 묻지도 않는다. 입력이 되는지 확인은 사용자가 직접 한다.
- 서비스 설치, 호스트 재시작, 방화벽 변경은 상태 변경이다. 계획과 영향을 먼저 보고하고 승인받은 뒤 실행한다.
- 사용자가 장비를 쓰는 중이면 화면·창·키보드 포커스를 뺏지 않는다. 호스트 재시작은 연결 중인 세션을 끊으므로 먼저 알린다.

## 진단 순서

증상을 듣고 바로 고치지 말고 아래 순서로 원인을 좁힌다. SSH로 닿으면 SSH에서 확인하는 쪽이 빠르다.

1. 호스트 상태: `tailremote status` (`C:\Program Files\TailRemote\tailremote.com status`)
   - `Status: Ready`인지, `Sessions:`에 지금 연결이 있는지, `service=installed`인지 본다.
   - `service=none`이면 Remote Unlock 보조 서비스가 없는 상태다.
2. 잠금 화면 여부: `Get-Process LogonUI`의 `SessionId`가 콘솔 세션(`quser`의 ID)과 같으면 잠금 화면으로 본다. 로그인·사용자 전환 중에도 뜰 수 있어 단정하지 말고, 뷰어에 잠금 화면이 보이는지 사용자에게 확인한다.
3. 서비스 상태: `Get-Service TailRemote`의 `Status`와 `StartType` (정상: `Running`, `Automatic`).
4. 호스트 프로세스 세션: `Get-Process TailRemote`의 `SessionId`가 0이면 화면 캡처가 안 되는 인스턴스다. 로그인 세션(보통 1)에서 떠야 한다.
5. 방화벽 범위: `TailRemote (TCP)`·`TailRemote (UDP)` 규칙의 원격 주소가 `LocalSubnet`과 tailnet 범위인지 본다. `Any`면 설치 프로그램이 되돌린 것이다.

## 증상별 대응

| 증상 | 원인 | 조치 |
|---|---|---|
| 화면은 오는데 키 입력만 안 됨 | 먼저 분기한다: 마우스는 되는지, 잠금 화면이 보이는지, 어느 뷰어(폰 화면 키보드·브라우저)인지. 잠금 화면이 보이고 `service=none`이면 Remote Unlock 서비스 없음이 원인이다. 영상은 오지만 잠금 화면·UAC 입력은 보조 서비스가 있어야 들어간다. 잠금 화면이 아니면 뷰어 포커스·IME·관리자 권한 앱(UIPI) 문제일 수 있다 | 잠금 화면 + `service=none`이면 Remote Unlock 켜기 (아래 절차). 아니면 뷰어 재접속, 입력 칸 클릭, IME 상태 확인 순으로 좁힌다 |
| 연결 자체가 안 됨 | 경로를 먼저 나눈다: Tailscale 7443인지 Direct 7444인지, 피어가 온라인인지(`tailremote status`의 `Peers:`), 호스트가 `Ready`인지 | 피어 오프라인이면 장비 전원·Tailscale부터, 호스트가 `Ready`가 아니면 호스트 복구 (아래 절차) |
| 서비스는 있는데 멈춰 있음 | `service=installed`인데 `Get-Service TailRemote`가 `Stopped`. 서비스를 멈추면 호스트도 같이 내려가 `Status: Not running`이 된다(2026-12-27 확인) | 승인 후 `Set-Service TailRemote -StartupType Automatic`, `Start-Service TailRemote`로 복구하고 `Ready` 재확인. 모듈 재실행도 같은 복구를 한다 |
| 주소는 열리는데 화면이 안 옴 | 호스트가 세션 0에서 실행 중이라 캡처 불가 | 호스트 복구 |
| 잘 되다가 갑자기 입력만 멈춤 | 뷰어 쪽 데이터 채널 문제일 수 있음 | 뷰어 새로고침·재접속 먼저. 그래도 안 되면 위 진단 순서 |
| 방화벽이 전체 허용(`Any`) | 설치 프로그램 재실행이 규칙을 되돌림 | 모듈 재실행 또는 규칙 원격 주소를 `LocalSubnet`, `100.64.0.0/10` <!-- secret-ok: tailnet CGNAT range, not a device address -->, `fd7a:115c:a1e0::/48`로 다시 좁힘 |

## Remote Unlock 켜기

검증된 방법(2026-12-27, samsung-550xda)은 설치 프로그램 재실행이다.

1. 접속 코드가 바뀌지 않았는지 대조할 수 있게, 실행 전에 `settings.json`의 토큰 해시만 기록한다. 값 자체를 출력하거나 백업본을 남기지 않는다. 백업이 필요하면 같은 폴더에 두고 작업 후 지운다.
2. 공식 설치 파일을 SHA-256과 코드 서명 확인 후 관리자 권한으로 실행한다. 인자는 `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART --remote-unlock`이다.
   - `TailRemote.exe --install-service`를 SSH 세션 0에서 직접 실행하면 멈추고 보이지 않는 패널만 떴다(2026-12-27 확인). 이 경로는 쓰지 않는다.
   - 모듈(`setup-tailremote.ps1`)을 다시 실행하면 이 과정을 포함해 방화벽 재축소까지 한 번에 된다. 단, 모듈에 `--remote-unlock` 처리가 들어간 버전인지 먼저 확인한다. 구버전 모듈은 SKIP으로 끝나 아무것도 안 한다.
   - 설치 프로그램은 최신 릴리스라 재실행이 버전 업그레이드를 겸할 수 있다. 호스트를 띄운 채 설치 프로그램이 안 끝날 수 있으니, 완료 판정은 서비스 등록과 `tailremote status`의 `Ready`로 하고 대기 상한을 둔다.
3. 설치 프로그램이 방화벽 규칙을 전체 허용으로 되돌리므로, 끝나면 규칙 범위를 다시 좁힌다.
4. 호스트가 세션 0에서 떴으면 로그인 세션에서 다시 띄운다(호스트 복구).
5. 검증: `Get-Service TailRemote`가 `Running`/`Automatic`, `tailremote status`가 `service=installed`와 `Status: Ready`, Direct Network 토큰 해시가 실행 전과 같은지 확인한다. 잠금 화면 PIN 입력은 사용자가 재접속해 직접 확인한다.
6. 되돌리기: 서비스를 끄려면 승인 후 `Stop-Service TailRemote`, `Set-Service TailRemote -StartupType Disabled`로 멈춘다. 완전 제거는 TailRemote 창에서 Remote Unlock을 끄는 쪽이 정식 경로다.

## 호스트 복구

호스트 프로세스를 끝내고 로그인 세션에서 다시 띄운다. SSH 세션에서 직접 띄우면 세션 0이라 캡처가 안 된다.

승인받은 뒤 실행한다. 연결 중인 세션은 끊긴다.

1. 로그인 세션의 트레이 호스트만 끝낸다. Remote Unlock 서비스도 같은 `TailRemote.exe`로 세션 0에서 돌므로, 이름으로 일괄 종료하면 서비스까지 죽는다. 서비스 PID(`Get-CimInstance Win32_Service -Filter "Name='TailRemote'"`의 `ProcessId`)를 제외하고 종료한다.
2. 예약 작업으로 로그인 세션에서 실행한다: 작업 동작은 `TailRemote.exe --tray`, 주체는 로그인 사용자, `LogonType Interactive`, `RunLevel Limited`. 모듈의 같은 패턴(작업 이름 `silent_sdk-tailremote-launch`, 5분 뒤 1회 트리거)을 재사용하고, 호스트가 뜬 것을 확인한 뒤 작업을 지운다. 바로 지우면 실행이 취소될 수 있다.
3. `tailremote status`가 `Ready`이고 디스플레이가 잡히는지, 서비스가 여전히 `Running`인지 확인한다.

## 보고

- 확인한 값(상태, 세션, 서비스, 잠금 여부)과 조치, 검증 결과를 구분해 보고한다.
- 접속 코드가 든 주소는 보고에 넣지 않는다. Tailscale 주소(7443)는 내부 보고에만 넣고, 외부 이슈·공개 저장소에는 가린다.
- 사용자가 직접 확인할 것(PIN 입력 등)은 미확인으로 남기고 확인을 요청한다.

## 화면 확인 (skydive)

SSH만으로는 화면 안을 볼 수 없다. 화면 확인이 필요하면 skydive 설치·실행 여부를 먼저 확인한다.

- skydive가 있으면 스크린샷으로 화면 상태를 확인해 디버깅한다. 클릭·키 입력은 지시자 승인 후에만 한다.
- skydive가 없지만 SSH가 가능하고 설치 가능한 환경이면, 임의로 설치하지 말고 설치해서 디버깅하겠다고 지시자에게 제안한다.
- 기존 `setup-skydive` 모듈이 있는 장비는 그 모듈로 설치·설정을 보장한다.
- 토큰 값은 기록·노출하지 않고 장비 파일에서만 읽는다.
- 스크린샷 결과의 `scale_x`·`scale_y`를 곱한 값이 실제 클릭 좌표다. 캡처 이미지의 픽셀 좌표를 그대로 보내지 않는다.
- `Esc`는 서버를 멈추므로 보내지 않는다. 사용자가 desktop을 쓰는 중이면 포커스를 뺏지 않는다.

## 도구 선택 (화면·브라우저·데스크톱 자동화)

원격제어·화면 확인·브라우저 조작은 층이 다르다. 작업에 맞는 층의 도구를 고르고, 아래 순서로 가벼운 방법부터 쓴다.

1. SSH·API·설정 파일로 되면 화면 도구를 쓰지 않는다.
2. 브라우저 안 작업은 DOM·접근성 트리로 읽는 도구를 스크린샷보다 먼저 쓴다. 토큰이 적고 좌표 추측이 없다.
3. 데스크톱 앱은 UI Automation 트리를 먼저 보고, 좌표 클릭은 마지막 수단이다.
4. 클릭·키 입력·폼 제출은 지시자 승인 후에만 한다. 읽기·스크린샷은 승인 없이 해도 된다.
5. 도구가 없지만 SSH가 가능하고 설치 가능한 환경이면, 임의로 설치하지 말고 설치해서 쓰겠다고 제안한다. 설치 전 텔레메트리·데이터 전송 설정을 확인하고 끌 수 있으면 끈다.

### 층별 도구

| 층 | 도구 | 쓰는 경우 | 주의 |
|---|---|---|---|
| 화면 전체 | TailRemote (정본) | 사람이 직접 보거나 잠금 화면·UAC 입력이 필요할 때 | 접속 코드·토큰 노출 금지 (안전 경계) |
| 화면 전체 대안 | Sunshine + Moonlight, RustDesk | TailRemote가 안 될 때의 예비 경로 | 새 상시 서비스가 늘어나므로 도입은 지시자 결정 |
| 데스크톱 UI | skydive | 스크린샷 확인, 승인 후 클릭·입력 | 토큰은 장비 파일에서만 읽는다 |
| 데스크톱 UI | Windows-MCP | Windows 앱을 UI Automation 트리로 읽고 조작할 때. 좌표보다 안정적. desktop은 `setup-windows-mcp.ps1` 모듈로 에이전트에 등록돼 있다 | MCP 서버를 네트워크에 열면 localhost 바인딩만 허용. SSH 세션 0에서는 서버가 뜨지 않으므로 로그인 세션에서 도는 에이전트 전용이다 |
| 데스크톱 UI | cua-driver (Hermes computer-use) | Hermes 세션 안에서 데스크톱을 조작할 때 | Hermes 전용 경로라 다른 에이전트와 공유 안 됨 |
| 데스크톱 UI | pywinauto·FlaUI 직접 스크립트 | 같은 조작을 반복·자동화할 때 | 일회성 확인에는 과하다 |
| 브라우저 | OpenCLI Browser | 로그인된 실제 Chrome 세션을 그대로 써야 할 때 | 로그인 세션은 계정 권한 그 자체다. 제출·결제·전송은 승인 후 |
| 브라우저 | Chrome DevTools MCP | 콘솔 오류·네트워크·성능까지 봐야 할 때 | CDP 포트를 외부에 열지 않는다 |
| 브라우저 | Playwright MCP | 격리 프로필로 재현·테스트할 때 | 로그인 세션이 없어 로그인부터 다시 해야 한다 |
| 브라우저 | agent-browser | 접근성 스냅샷과 요소 참조로 빠르게 조작할 때. 토큰 절약 | 전용 Chrome for Testing이라 실제 프로필과 분리됨 |
| 브라우저 | Aside | 에이전트 전용 브라우저가 필요할 때 | 헤드리스 불가, 분석 전송 끄기 확인 |

### 선택 기준

- 로그인 상태가 필요하면 OpenCLI Browser, 아니면 agent-browser나 Playwright MCP.
- 오류 원인이 콘솔·네트워크에 있으면 Chrome DevTools MCP.
- 브라우저 밖 Windows 앱이면 Windows-MCP, 화면만 확인하면 skydive.
- 사람이 봐야 하거나 잠금 화면이면 TailRemote.
- 같은 작업을 주기적으로 반복하면 도구 조작이 아니라 스크립트·모듈로 만든다.

## 에이전트 CLI 경유 장비 제어

SSH로 닿는 장비에 에이전트 CLI(opencode 등)가 설치돼 있으면, 그 에이전트에게 자연어로 지시해 장비 동작을 실행시킬 수 있다. 직접 명령을 짜기 어려운 일이나, 에이전트가 판단해 실행하는 경로 자체를 시험할 때 쓴다.

- 검증 사례 (2026-12-28, samsung-550xda): SSH에서 `cmd /c "opencode run \"...\" < NUL"`로 종료를 지시하자 opencode가 `shutdown /s /t 30`을 직접 실행했고, 40초 뒤 SSH 무응답으로 전원 꺼짐을 확인했다.
- PowerShell은 `<` 리다이렉트를 지원하지 않으므로 stdin 닫기는 `cmd /c "... < NUL"`로 감싼다. 닫지 않으면 입력 대기에 걸릴 수 있다.
- 지시문은 영어로 쓰는 편이 인코딩 깨짐이 없다. 실행할 명령을 지시문에 명시하면 에이전트 판단 편차를 줄일 수 있다.
- 무료 모델 사용량이 소진되면 실행이 안 된다. 실패하면 사용량부터 확인한다.
- 종료·재부팅 같은 되돌리기 어려운 동작은 지시자 승인 후에만 시킨다. 원격으로 다시 켜는 방법(Wake-on-LAN 등)이 확인되지 않은 장비는 끄면 직접 전원을 눌러야 한다.
