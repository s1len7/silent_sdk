# 유튜브 공용 모듈

PhoneBox와 silent-hub가 함께 쓰는 유튜브 제어 모듈입니다.

## 파일

- `youtube-singleton.ps1`: 유튜브 위젯 싱글톤 재생·일시정지·종료. 이미 열린 유튜브 창·탭이 있으면 미디어 세션(SMTC)으로 재생하고(창으로 이동하지 않아 포커스를 뺏지 않습니다), 없을 때만 공용 웹 위젯 실행기 [`platform-windows/open-web-widget.ps1`](../platform-windows/open-web-widget.ps1)로 세로 Chrome 앱 창(`--app=`, 기본 390×844·1번 메인모니터 정중앙)을 열어 재생합니다. 트레이의 `🪟 YouTube 위젯 창`도 같은 실행기로 같은 싱글톤 창을 엽니다. 창·탭 탐색은 공용 도우미 [`platform-windows/web-widget.ps1`](../platform-windows/web-widget.ps1) 한 곳만 씁니다. 일시정지는 화면을 건드리지 않습니다.
- `youtube-common.ps1`: 두 감시 프로그램이 dot-source로 함께 쓰는 공용 도우미. 유튜브 창 제목 판정(`Test-YouTubeWindowTitle`), 전면 창 확인·유튜브 창 탐색(`ForegroundCheck`), WinRT SMTC 미디어 세션 조회(`Get-ChromeMediaSession`), 유튜브 창 캐시 조회(`Get-YouTubeWindow`), 감시 로그(`Write-YouTubeWatcherLog`), 싱글톤 파일 잠금(`Enter-YouTubeWatcherLock`), `tray-config.json` 캐시(`Read-TrayConfigCached`)를 한 곳에 둡니다.
- `youtube-ad-skip.ps1`: 광고 건너뛰기 버튼이 나타날 때 자동으로 눌러 주는 감시 프로그램입니다. `tray-config.json`의 `youtube.adSkip.enabled`가 켜져 있으면 silent-hub 트레이와 함께 자동으로 시작합니다. 못 건너뛰는 광고는 그대로 재생됩니다. 버튼 클릭(UIAutomation Invoke)은 Chrome 창을 전면으로 끌어올려 키보드 포커스를 뺏으므로, 광고 건너뛰기는 유튜브 창이 이미 전면일 때만 누릅니다. 유튜브 창은 일반 Chrome 탭 창(`... - Google Chrome`, `... - Chrome`)과 `--app=` 위젯 창(`YouTube`, `<영상 제목> - YouTube`)을 제목으로 판정하며, 건너뛰기 버튼은 한국어·영어 이름(`건너뛰기`, `광고 건너뛰기`, `Skip`, `Skip ad`, `Skip Ads`, `Skip in 3` 등)을 정규식으로 비교합니다. 이어서 시청 팝업 해제와 비활성 탭 광고 일시정지 재개는 `youtube-auto-resume.ps1`로 분리되어 이 파일에는 없습니다.
- `youtube-auto-resume.ps1`: 이어서 시청 팝업 자동 해제와 비활성 탭 광고 일시정지 자동 재개를 맡는 감시 프로그램입니다. `tray-config.json`의 `youtube.autoResume.enabled`가 켜져 있으면 silent-hub 트레이와 함께 자동으로 시작합니다(트레이 메뉴에는 이 항목이 없습니다).
  - **이어서 시청 팝업**: 창의 텍스트에서 `동영상이 일시중지되었습니다`, `이어서 시청하시겠어요`, `Video paused`, `Continue watching`, `Are you still watching` 같은 문구를 찾으면 ① 먼저 미디어 세션(SMTC) `TryPlayAsync()`로 재생을 시도하고(포커스가 바뀌지 않습니다) ② 실제 재생 상태가 `Playing`이 되지 않았고 유튜브 창이 이미 전면일 때만 `예` / `Yes` 버튼을 UIAutomation `InvokePattern`으로 누릅니다(폴백). 배경 창이면 포커스를 뺏지 않도록 누르지 않고 `background-skipped`로 남깁니다.
  - **비활성 탭 광고 일시정지**: 유튜브 창이 보이지 않아도 미디어 세션을 보고, 미디어 세션 제목이 본영상 제목과 다르고 길이가 짧은 경우나 광고 소재 형식 제목인 경우에만 광고로 판정해 SMTC 재생으로 재개합니다. 본영상을 일부러 멈춘 경우(제목이 본영상과 같음)는 재개하지 않습니다.

## 설정

재생 주소와 감시 설정은 `tools/silent-hub/tray-config.json`의 `youtube` 항목에서 바꿀 수 있습니다.

- 광고 스킵: `youtube.adSkip.enabled`가 켜져 있으면 트레이와 함께 광고 스킵 감시가 자동으로 시작하고, 확인 간격은 `youtube.adSkip.pollSeconds`입니다. 동작 기록은 저장소 `tmp/logs/youtube-ad-skip.log`에 남습니다(폴더가 없으면 자동으로 만듭니다).
- 자동 재개: `youtube.autoResume.{enabled, pollSeconds, retrySeconds, adMaxDurationSeconds, adTitlePatterns}`.
  - `enabled`: 자동 재개 감시 시작 여부(기본 켜짐).
  - `pollSeconds`: 폴링 간격(기본 1초).
  - `retrySeconds`: 이어서 시청 팝업 문구 탐색과 재시도, 비활성 탭 광고 판정 간격(기본 10초).
  - `adMaxDurationSeconds`: 이 길이(기본 180초)보다 짧은 미디어 세션만 광고로 봅니다.
  - `adTitlePatterns`: 본영상 제목을 모를 때 광고 소재 형식 제목을 고르는 정규식 배열.
  - **전환 호환**: 예전 `youtube.resumePrompt` 키만 남아 있으면 `youtube-auto-resume.ps1`과 트레이가 그 값을 대신 읽습니다. 둘 다 있으면 `youtube.autoResume`가 우선합니다.
  - 동작 기록은 저장소 `tmp/logs/youtube-auto-resume.log`에 남습니다(폴더가 없으면 자동으로 만듭니다).

## 진단·기록

두 감시 프로그램 모두 유튜브 창 판정 결과(`youtube window matched`), 제목에 YouTube가 들어가는데 유튜브 창으로 판정되지 않은 창(`youtube-like window title not matched`), 창을 못 찾음(`youtube window not found`)을 자기 로그에 남깁니다.

- `youtube-ad-skip.ps1`: `tmp/logs/youtube-ad-skip.log`에 건너뛰기와 비슷하지만 규칙에 맞지 않는 버튼 이름, 건너뛰기 버튼 누름·실패를 남깁니다. `-Diagnose`는 버튼을 누르지 않고 보이는 창 제목과 유튜브 창 판정, 버튼 이름, 미디어 세션을 출력합니다.
- `youtube-auto-resume.ps1`: `tmp/logs/youtube-auto-resume.log`에 실제 시도 경로를 남깁니다 — `path=smtc-resumed`(SMTC 재생으로 해제), `path=dialog-clicked`(전면 창에서 `예`/`Yes` 버튼 클릭), `path=background-skipped`(배경 창이라 클릭하지 않음), `path=dialog-not-found`(전면 창이지만 확인 버튼을 못 찾음, 비슷한 버튼 이름 포함), `path=dialog-click-failed`(버튼 클릭 실패). 비활성 탭 광고 일시정지 재개는 `youtube ad paused: path=smtc-resumed`로 남깁니다. `-Diagnose`는 버튼을 누르지 않고 보이는 창 제목과 유튜브 창 판정, 이어서 시청 팝업 문구(`resume prompt: FOUND [...]`), `예`/`Yes` 버튼 이름(`[RESUME-CONFIRM]`), 미디어 세션 상태를 출력합니다.
- 한 번만 검사할 때는 두 스크립트 모두 `-Once`를 씁니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\silent-hub\youtube\youtube-ad-skip.ps1 -Diagnose
powershell -NoProfile -ExecutionPolicy Bypass -File tools\silent-hub\youtube\youtube-auto-resume.ps1 -Diagnose
```
