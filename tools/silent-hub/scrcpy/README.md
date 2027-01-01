# scrcpy 폰 연결

안드로이드 폰 화면을 PC 창에 띄워 마우스·키보드로 제어하는 silent-hub 서브모듈입니다. 설치(Windows)는 셋업 모듈([devices/generic-windows/scripts/setup-scrcpy.ps1](../../../devices/generic-windows/scripts/setup-scrcpy.ps1))이 맡고, 평소 연결은 이 폴더의 `connect-scrcpy.ps1`(Windows) 또는 `connect-scrcpy.sh`(macOS·Linux)로 합니다.

## 쓰는 법

1. 폰에서 개발자 옵션 → 무선 디버깅을 켜고, PC와 같은 Wi-Fi에 둡니다. USB로 붙인 폰은 그대로 두면 함께 잡힙니다.
2. silent-hub 아이콘 오른쪽 클릭 메뉴의 `📱 안드로이드 폰 연결`을 누르거나, `connect-scrcpy.bat`을 더블클릭하거나, 아래 명령을 실행하면 폰을 찾아 연결하고 화면 창을 띄웁니다. 폰별로 메뉴를 나누고 싶으면 `tools/silent-hub/tray-config.json`에 `scrcpy.devices` 목록(`{"name": "<이름>", "serial": "<시리얼에 포함된 글자>"}`)을 추가합니다.

```powershell
& "$HOME\silent_sdk\tools\silent-hub\scrcpy\connect-scrcpy.ps1"
```

### 연결 방식 세 가지

**1. 전체 연결** — 인자 없이 실행하면 발견된 폰을 전부 엽니다. 무선 디버깅 폰(mDNS)과 USB로 붙은 폰을 함께 찾으므로 무선 폰이 있어도 USB 폰이 빠지지 않고, USB 폰이 여러 대여도 모두 열립니다.

```powershell
& "$HOME\silent_sdk\tools\silent-hub\scrcpy\connect-scrcpy.ps1"
```

**2. 선택적 다중 연결** — `-Serial`에 시리얼 조각을 쉼표로 이어 붙이거나 문자열 배열로 넘기면, 그중 하나라도 시리얼에 포함된 폰을 모두 엽니다.

```powershell
& "$HOME\silent_sdk\tools\silent-hub\scrcpy\connect-scrcpy.ps1" -Serial R3KL,R5CM
& "$HOME\silent_sdk\tools\silent-hub\scrcpy\connect-scrcpy.ps1" -Serial @('R3KL', 'R5CM')
```

**3. 특정 장비 단일 선택 연결** — 한 폰만 잡히도록 `-Serial`을 주고 `-Name`으로 창 제목을 정합니다.

```powershell
& "$HOME\silent_sdk\tools\silent-hub\scrcpy\connect-scrcpy.ps1" -Serial R3KL -Name <이름>
```

### 연결 전 목록 확인

`-ListOnly`는 연결하거나 창을 띄우지 않고 지금 잡히는 폰 목록을 JSON 배열로 출력합니다. `-Serial`과 함께 쓰면 걸러진 결과만 보여 줍니다. 스크립트·TUI·웹에서 무엇이 잡혔는지 먼저 보고 고를 때 씁니다.

```powershell
& "$HOME\silent_sdk\tools\silent-hub\scrcpy\connect-scrcpy.ps1" -ListOnly
```

```json
[
  {
    "serial": "adb-R3KLAAA-abcde",
    "kind": "wireless",
    "address": "192.168.0.11:37001",
    "adbTarget": "adb-R3KLAAA-abcde._adb-tls-connect._tcp",
    "connected": false,
    "scrcpyRunning": false
  },
  {
    "serial": "R5CM1234",
    "kind": "usb",
    "address": "R5CM1234",
    "adbTarget": "R5CM1234",
    "connected": true,
    "scrcpyRunning": true
  }
]
```

- 처음 한 번만 폰의 "페어링 코드로 기기 페어링" 화면을 열어 두고 6자리 코드를 입력합니다. 이후에는 코드 없이 연결됩니다.
- `-Serial`은 시리얼에 그 글자가 포함된 폰을 고릅니다. 다른 폰과 겹치지 않을 만큼만 적으면 되고 자리수는 정해져 있지 않습니다. 무선 폰은 mDNS 이름(`adb-...`)에서, USB 폰은 시리얼 번호에서 찾습니다. 여러 폰이 걸리면 `-Name`은 쓰이지 않고 창 제목은 폰 모델명이 됩니다.
- 같은 폰이 mDNS와 USB 양쪽에 보이면 한 번만 엽니다(mDNS 항목을 쓰고 USB 항목은 건너뜁니다).
- `-Serial`에 맞는 폰이 없으면 `-ListOnly`는 `[]`를 출력하고, 연결 모드는 어떤 폰이 잡혔는지 알려 주며 멈춥니다.
- 이미 창이 떠 있는 폰은 중복 실행하지 않습니다.
- 마우스 오른쪽 클릭은 뒤로 가기, 가운데 클릭은 홈입니다.
- 충전 중에는 화면이 꺼지지 않게 유지합니다(`--stay-awake`). 화면 꺼짐으로 무선 연결이 끊기는 것을 막기 위해서입니다.
- 키보드는 물리 키보드 방식(`--keyboard=uhid`)으로 보냅니다. 기본 방식은 한글 조합 입력이 안 됩니다. 처음 한 번은 폰 설정 → 일반 → 언어 및 입력 → 물리 키보드에서 한국어 레이아웃을 골라야 합니다(scrcpy 창에서 Alt+k를 누르면 그 설정 화면이 열립니다). 한/영 전환은 한/영 키가 아니라 Shift+Space를 쓰고, 폰에 중국어 등 다른 언어가 함께 있으면 Shift+Space를 누를 때마다 언어가 순환하므로 한국어가 나올 때까지 눌러야 합니다. PC에서 복사한 한글은 scrcpy 창에서 Ctrl+V로 붙여넣을 수도 있습니다. 입력할 때마다 화면 키보드가 오르내리며 레이아웃이 흔들리는 것을 막기 위해, 연결 스크립트가 폰의 `스크린 키보드 표시`를 자동으로 끕니다(`show_ime_with_hard_keyboard=0`). 이 설정은 물리 키보드가 붙어 있을 때만 적용되므로, scrcpy를 끊고 폰으로 가면 화면 키보드는 정상적으로 뜹니다.
- 안드로이드 버전은 `ro.build.version.sdk`로 읽습니다. API 28 이하(안드로이드 9 이하)는 `/dev/uhid` 권한이 없어 `--keyboard=uhid`가 `UhidManager.open` EACCES로 죽으므로 `--keyboard=sdk --mouse=sdk`로 자동 전환하고, API 30 미만(안드로이드 11 미만)은 `--no-audio`를 붙입니다. 버전을 읽지 못하면 기존처럼 `--keyboard=uhid`를 씁니다. 무선 폰은 adb가 mDNS 이름으로 붙잡든 `ip:port`로 붙잡든 실제로 붙은 쪽을 찾아 scrcpy에 넘깁니다. TUI `Phones` 목록은 `연결됨`(scrcpy 창 실행 중)·`adb 연결됨`(adb만 연결)·`연결 실패`(마지막 시도 실패)·`미연결`로 구분합니다.

### macOS·Linux (`connect-scrcpy.sh`)

macOS·Linux에서는 `connect-scrcpy.sh`가 `connect-scrcpy.ps1`과 같은 세 가지 연결 방식과 같은 JSON 목록을 제공합니다. 옵션 이름만 `--serial`, `--name`, `--list`로 다릅니다(대소문자를 가리지 않고 시리얼 조각을 찾습니다).

먼저 `adb`와 `scrcpy`를 설치합니다(macOS: `brew install android-platform-tools scrcpy`, Debian/Ubuntu: `sudo apt install adb scrcpy`). 스크립트에는 실행 권한이 붙어 있으므로 저장소 루트에서 바로 실행합니다.

```bash
# 1. 전체 연결 (무선 mDNS + USB)
tools/silent-hub/scrcpy/connect-scrcpy.sh

# 2. 선택적 다중 연결 (쉼표 구분 또는 --serial 반복)
tools/silent-hub/scrcpy/connect-scrcpy.sh --serial R3KL,R5CM
tools/silent-hub/scrcpy/connect-scrcpy.sh --serial R3KL --serial R5CM

# 3. 특정 장비 단일 선택 + 창 제목
tools/silent-hub/scrcpy/connect-scrcpy.sh --serial R3KL --name my-phone

# 연결 전 목록 확인 (JSON, 연결·창 없음)
tools/silent-hub/scrcpy/connect-scrcpy.sh --list
```

`--list`는 `-ListOnly`와 같은 모양의 JSON 배열을 출력합니다. 필터가 아무 폰과도 맞지 않으면 `[]`를 출력합니다.

```json
[
  {
    "serial": "adb-R3KLAAA-abcde",
    "kind": "wireless",
    "address": "192.168.0.11:37001",
    "adbTarget": "adb-R3KLAAA-abcde._adb-tls-connect._tcp",
    "connected": false,
    "scrcpyRunning": false
  },
  {
    "serial": "R5CM1234",
    "kind": "usb",
    "address": "R5CM1234",
    "adbTarget": "R5CM1234",
    "connected": true,
    "scrcpyRunning": true
  }
]
```

- `--list`는 `adb`만 있으면 되고 `scrcpy`는 필요 없습니다. 연결하지 않고 창도 띄우지 않습니다.
- `--name`은 정확히 한 대가 선택됐을 때만 창 제목으로 쓰이고, 여러 대가 걸리면 폰 모델명이 창 제목이 됩니다.
- 페어링이 필요한 폰은 터미널에서 6자리 코드를 한 번 입력합니다. 터미널이 아닌 곳(비대화형 실행)에서 페어링이 필요하면 코드를 요구하지 않고 안내 메시지와 함께 실패합니다.
- 이미 같은 폰(`adbTarget`)으로 `scrcpy`가 실행 중이면 중복 실행하지 않고 건너뜁니다(`ps`로 확인).
- macOS 기본 `/bin/bash`(bash 3.2)에서도 동작합니다. scrcpy 창은 백그라운드로 띄우고 스크립트는 바로 끝납니다.

## TUI·웹 `Phones` 페이지

silent-hub의 TUI(`tui.py`)와 웹 모니터(`/tui`)에는 `Phones` 탭이 있습니다. `core_scrcpy.py`가 이 폴더의 `connect-scrcpy.ps1 -ListOnly`(Windows) 또는 `connect-scrcpy.sh --list`(macOS·Linux)를 `shell=False`와 시리얼 토큰 정규식 검증으로 실행해, 위 JSON 목록을 공용 `tui_pages.page_items()` 모델로 보여 줍니다. 웹 화면도 같은 서버 렌더링을 쓰므로 별도 웹 전용 기능이 없습니다.

- `w`/`s`·`↑`/`↓`: 폰 선택
- `Space`: 현재 폰 다중 선택 표시(`[x]`/`[ ]`)
- `Enter`: 선택한 폰이 있으면 모두 연결, 없으면 커서의 폰 하나 연결
- `a`: 발견된 모든 폰 연결
- `r`: 폰 목록 새로고침
- `Esc`/`q`: Monitor로 복귀

폰 목록은 5초 캐시하고 오래되면 배경에서 갱신하며, 연결은 백그라운드에서 실행해 화면을 막지 않습니다. `adb`가 없거나 발견된 폰이 없으면 페이지 안에 안내 문구를 보여 줍니다.

## 파일

- `connect-scrcpy.ps1`: 무선 디버깅 폰(mDNS)과 USB 폰을 찾아 페어링(처음만)·연결하고 scrcpy 창을 띄웁니다. 전체 연결·`-Serial` 다중/단일 선택·`-ListOnly` 목록 출력을 지원합니다. 화면 없는 세션(SSH)에서 실행해도 창은 로그인한 사용자 화면에 뜹니다.
- `connect-scrcpy.sh`: macOS·Linux용 스크립트입니다. 전체 연결·`--serial` 다중/단일 선택·`--name`·`--list` JSON 출력이 `connect-scrcpy.ps1`과 1:1로 같습니다.
- `connect-scrcpy.bat`: 탐색기에서 더블클릭해 실행하는 래퍼입니다. 인자는 그대로 넘어가므로 `connect-scrcpy.bat -Serial R3KL,R5CM`이나 `connect-scrcpy.bat -Serial <시리얼에 포함된 글자> -Name <이름>`처럼 쓸 수도 있습니다.
