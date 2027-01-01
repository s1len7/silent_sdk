# 유튜브 공용 모듈

PhoneBox와 silent-hub가 함께 쓰는 유튜브 제어 모듈입니다.

## 파일

- `youtube-singleton.ps1`: 유튜브 위젯 싱글톤 재생·일시정지·종료. 이미 열린 유튜브 창·탭이 있으면 미디어 세션(SMTC)으로 재생하고(창으로 이동하지 않아 포커스를 뺏지 않습니다), 없을 때만 공용 웹 위젯 실행기 [`platform-windows/open-web-widget.ps1`](../platform-windows/open-web-widget.ps1)로 세로 Chrome 앱 창(`--app=`, 기본 420×760)을 열어 재생합니다. 트레이의 `🪟 YouTube 위젯 창`도 같은 실행기로 같은 싱글톤 창을 엽니다. 창·탭 탐색은 공용 도우미 [`platform-windows/web-widget.ps1`](../platform-windows/web-widget.ps1) 한 곳만 씁니다. 일시정지는 화면을 건드리지 않습니다.
- `youtube-ad-skip.ps1`: 광고 건너뛰기 버튼이 나타날 때 자동으로 눌러 주는 감시 프로그램입니다. `tray-config.json`의 `youtube.adSkip.enabled`가 켜져 있으면 silent-hub 트레이와 함께 자동으로 시작합니다. 못 건너뛰는 광고는 그대로 재생됩니다. 버튼 클릭(UIAutomation Invoke)은 Chrome 창을 전면으로 끌어올려 키보드 포커스를 뺏으므로, 광고 건너뛰기는 유튜브 창이 이미 전면일 때만 누릅니다. 유튜브 창은 일반 Chrome 탭 창(`... - Google Chrome`, `... - Chrome`)과 `--app=` 위젯 창(`YouTube`, `<영상 제목> - YouTube`)을 제목으로 판정하며, 건너뛰기 버튼은 한국어·영어 이름(`건너뛰기`, `광고 건너뛰기`, `Skip`, `Skip ad`, `Skip Ads`, `Skip in 3` 등)을 정규식으로 비교합니다. "동영상이 일시중지되었습니다. 이어서 시청하시겠어요?" 프롬프트는 예 버튼을 누르지 않고 미디어 세션 재생으로 이어서 재생하므로 포커스가 바뀌지 않습니다. 유튜브가 비활성 탭이라 창이 보이지 않을 때 광고가 일시정지되면, 미디어 세션 제목이 본영상 제목과 다르고 길이가 짧은 경우나 광고 소재 형식 제목인 경우에만 광고로 판정해 재개합니다. 본영상을 일부러 멈춘 경우는 재개하지 않습니다.

## 설정

재생 주소와 광고 스킵 설정은 `tools/silent-hub/tray-config.json`의 `youtube` 항목에서 바꿀 수 있습니다. `youtube.adSkip.enabled`가 켜져 있으면 트레이와 함께 광고 스킵 감시가 자동으로 시작하고, 확인 간격은 `youtube.adSkip.pollSeconds`입니다. 이어서 시청 프롬프트 자동 재생은 `youtube.resumePrompt.enabled`로 켜고 끄고, 재시도 간격은 `youtube.resumePrompt.retrySeconds`(기본 10초)이고, 광고 판정 기준은 `youtube.resumePrompt.adMaxDurationSeconds`(기본 180초)와 `youtube.resumePrompt.adTitlePatterns`(광고 소재 형식 제목 정규식 배열)입니다. 동작 기록은 `youtube-ad-skip.log`에 남습니다.

## 진단·기록

`youtube-ad-skip.ps1`은 `youtube-ad-skip.log`에 유튜브 창 판정 결과(`youtube window matched`), 제목에 YouTube가 들어가는데 유튜브 창으로 판정되지 않은 창(`youtube-like window title not matched`), 건너뛰기와 비슷하지만 규칙에 맞지 않는 버튼 이름, 건너뛰기 버튼 누름·실패를 남깁니다. Windows에서 실제 창 제목과 버튼 이름을 확인할 때는 버튼을 누르지 않는 읽기 전용 진단 `-Diagnose`(보이는 창 제목과 유튜브 창 판정, 버튼 이름, 미디어 세션 출력)를, 한 번만 검사할 때는 `-Once`를 씁니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\silent-hub\youtube\youtube-ad-skip.ps1 -Diagnose
```
