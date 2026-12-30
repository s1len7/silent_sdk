# scrcpy 폰 연결

안드로이드 폰 화면을 PC 창에 띄워 마우스·키보드로 제어하는 silent-tray 서브모듈입니다. 설치는 셋업 모듈([devices/generic-windows/scripts/setup-scrcpy.ps1](../../../devices/generic-windows/scripts/setup-scrcpy.ps1))이 맡고, 평소 연결은 이 폴더의 `connect-scrcpy.ps1`로 합니다.

## 쓰는 법

1. 폰에서 개발자 옵션 → 무선 디버깅을 켜고, PC와 같은 Wi-Fi에 둡니다.
2. silent-tray 아이콘 오른쪽 클릭 메뉴의 `📱 안드로이드 폰 연결`을 누르거나, `connect-scrcpy.bat`을 더블클릭하거나, 아래 명령을 실행하면 폰을 찾아 연결하고 화면 창을 띄웁니다. 폰별로 메뉴를 나누고 싶으면 `tools/silent-tray/tray-config.json`에 `scrcpy.devices` 목록(`{"name": "<이름>", "serial": "<시리얼에 포함된 글자>"}`)을 추가합니다.

```powershell
& "$HOME\silent_sdk\tools\silent-tray\scrcpy\connect-scrcpy.ps1"
```

특정 폰만 이름 붙여 열려면 이렇게 실행합니다.

```powershell
& "$HOME\silent_sdk\tools\silent-tray\scrcpy\connect-scrcpy.ps1" -Serial <시리얼에 포함된 글자> -Name <이름>
```

- 처음 한 번만 폰의 "페어링 코드로 기기 페어링" 화면을 열어 두고 6자리 코드를 입력합니다. 이후에는 코드 없이 연결됩니다.
- 폰이 여러 대면 기본은 발견된 폰을 전부 엽니다. 하나만 열려면 `-Serial <시리얼에 포함된 글자>`를 붙입니다. 시리얼에 그 글자가 포함된 폰이 전부 열리므로, 다른 폰과 겹치지 않을 만큼만 적으면 됩니다. 자리수는 정해져 있지 않습니다. 창 제목은 `-Name <이름>`으로 정합니다.
- 무선 폰이 안 보이면 USB로 붙은 폰을 대신 사용합니다.
- 이미 창이 떠 있는 폰은 중복 실행하지 않습니다.
- 마우스 오른쪽 클릭은 뒤로 가기, 가운데 클릭은 홈입니다.
- 충전 중에는 화면이 꺼지지 않게 유지합니다(`--stay-awake`). 화면 꺼짐으로 무선 연결이 끊기는 것을 막기 위해서입니다.
- 키보드는 물리 키보드 방식(`--keyboard=uhid`)으로 보냅니다. 기본 방식은 한글 조합 입력이 안 됩니다. 처음 한 번은 폰 설정 → 일반 → 언어 및 입력 → 물리 키보드에서 한국어 레이아웃을 골라야 합니다(scrcpy 창에서 Alt+k를 누르면 그 설정 화면이 열립니다). 한/영 전환은 한/영 키가 아니라 Shift+Space를 쓰고, 폰에 중국어 등 다른 언어가 함께 있으면 Shift+Space를 누를 때마다 언어가 순환하므로 한국어가 나올 때까지 눌러야 합니다. PC에서 복사한 한글은 scrcpy 창에서 Ctrl+V로 붙여넣을 수도 있습니다. 입력할 때마다 화면 키보드가 오르내리며 레이아웃이 흔들리는 것을 막기 위해, 연결 스크립트가 폰의 `스크린 키보드 표시`를 자동으로 끕니다(`show_ime_with_hard_keyboard=0`). 이 설정은 물리 키보드가 붙어 있을 때만 적용되므로, scrcpy를 끊고 폰으로 가면 화면 키보드는 정상적으로 뜹니다.

## 파일

- `connect-scrcpy.ps1`: 무선 디버깅 폰을 mDNS로 찾아 페어링(처음만)·연결하고 scrcpy 창을 띄웁니다. 화면 없는 세션(SSH)에서 실행해도 창은 로그인한 사용자 화면에 뜹니다.
- `connect-scrcpy.bat`: 탐색기에서 더블클릭해 실행하는 래퍼입니다. 인자는 그대로 넘어가므로 `connect-scrcpy.bat -Serial <시리얼에 포함된 글자> -Name <이름>`처럼 쓸 수도 있습니다.
