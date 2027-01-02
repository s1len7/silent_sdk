# 유튜브 공용 모듈

PhoneBox와 silent-hub가 함께 쓰는 유튜브 제어 모듈입니다.

## 파일

- `youtube-singleton.ps1`: 유튜브 위젯 싱글톤 재생·일시정지·종료. 이미 열린 유튜브 창·탭이 있으면 미디어 세션(SMTC)으로 재생하고(창으로 이동하지 않아 포커스를 뺏지 않습니다), 없을 때만 공용 웹 위젯 실행기 [`platform-windows/open-web-widget.ps1`](../platform-windows/open-web-widget.ps1)로 세로 Chrome 앱 창(`--app=`, 기본 390×844·1번 메인모니터 정중앙)을 열어 재생합니다. 트레이의 `🪟 YouTube 위젯 창`도 같은 실행기로 같은 싱글톤 창을 엽니다. 창·탭 탐색은 공용 도우미 [`platform-windows/web-widget.ps1`](../platform-windows/web-widget.ps1) 한 곳만 씁니다. 일시정지는 화면을 건드리지 않습니다.
- `youtube-common.ps1`: 두 감시 프로그램이 dot-source로 함께 쓰는 공용 도우미. 유튜브 창 제목 판정(`Test-YouTubeWindowTitle`), 전면 창 확인·유튜브 창 탐색(`ForegroundCheck`), WinRT SMTC 미디어 세션 조회(`Get-ChromeMediaSession`), 유튜브 창 캐시 조회(`Get-YouTubeWindow`), 감시 로그(`Write-YouTubeWatcherLog`), 싱글톤 파일 잠금(`Enter-YouTubeWatcherLock`), `tray-config.json` 캐시(`Read-TrayConfigCached`)를 한 곳에 둡니다.
- `youtube-ad-skip.ps1`: 광고 건너뛰기 버튼이 나타날 때 자동으로 눌러 주는 감시 프로그램입니다. `tray-config.json`의 `youtube.adSkip.enabled`가 켜져 있으면 silent-hub 트레이와 함께 자동으로 시작합니다. 못 건너뛰는 광고는 그대로 재생됩니다. 버튼 클릭(UIAutomation Invoke)은 Chrome 창을 전면으로 끌어올려 키보드 포커스를 뺏으므로, 광고 건너뛰기는 유튜브 창이 이미 전면일 때만 누릅니다. 유튜브 창은 일반 Chrome 탭 창(`... - Google Chrome`, `... - Chrome`)과 `--app=` 위젯 창(`YouTube`, `<영상 제목> - YouTube`)을 제목으로 판정하며, 건너뛰기 버튼은 한국어·영어 이름(`건너뛰기`, `광고 건너뛰기`, `Skip`, `Skip ad`, `Skip Ads`, `Skip in 3` 등)을 정규식으로 비교합니다. 이어서 시청 팝업 해제와 비활성 탭 광고 일시정지 재개는 `youtube-auto-resume.ps1`로 분리되어 이 파일에는 없습니다.
- `setup-youtube-pip.ps1`: Chrome 내장 자동 PiP 일회성 설정 도우미입니다. Chrome 설치 경로와 버전(내장 자동 PiP는 Chrome 134+)을 확인하고, `-OpenSettings`로 `chrome://settings/content/autoPictureInPicture`를, `-OpenFlags`로 `chrome://flags/#auto-picture-in-picture-on-window-occluded`를 엽니다. 사용자 프로필 파일이나 확장을 직접 조작하지 않습니다.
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

## 자동 PiP (Chrome 내장)

유튜브 위젯 창(`--app=`)에서 다른 탭으로 전환하면 Chrome 134+ 내장 자동 PiP가, 다른 창이 위젯을 완전히 가리면 `AutoPictureInPictureOnWindowOccluded`가 켜진 최신 Chrome이 영상만 항상 위 미니 창으로 띄우고, 돌아오면 원래대로 닫습니다. 확장 설치는 필요 없고 일회성 사이트 권한 설정만 하면 됩니다(공식 문서: https://developer.chrome.com/blog/automatic-picture-in-picture-media-playback , 도움말: https://support.google.com/chrome/answer/9692215 , 소스: https://github.com/chromium/chromium `chrome/browser/picture_in_picture/auto_picture_in_picture_tab_helper.cc`, 라이선스 BSD-3-Clause).

1. `setup-youtube-pip.ps1 -OpenSettings`로 `chrome://settings/content/autoPictureInPicture`를 열고 `youtube.com`의 **Automatic picture-in-picture**를 **Allow**로 설정합니다. YouTube 페이지의 정보 아이콘 → Automatic picture-in-picture → Allow나, 처음 자동 PiP가 뜰 때 Chrome이 묻는 창의 **Allow on every visit**로도 됩니다.
2. 다른 창에 가려질 때도 자동 PiP가 뜨게 하는 `AutoPictureInPictureOnWindowOccluded`는 최신 Chrome(Chromium 2026-12-03 `e2dd271b` 커밋부터 Windows·macOS·Linux·ChromeOS 기본 켜짐)에 포함돼 있습니다. 구버전이면 `setup-youtube-pip.ps1 -OpenFlags`로 여는 `chrome://flags/#auto-picture-in-picture-on-window-occluded`를 Enabled로 바꾸고 Chrome을 재시작합니다.

**최소화 한계**: Chromium 자동 PiP 도우미는 최소화된 창을 `HIDDEN`으로 보고 의도적으로 처리하지 않습니다(`auto_picture_in_picture_tab_helper.cc`의 `OnOcclusionStateChanged` `OcclusionState::kHidden` 분기 — "Don't make any changes for a hidden state"). 그래서 **위젯 창을 최소화할 때는 Chrome 내장 자동 PiP가 뜨지 않습니다.** 최소화에서도 자동 PiP를 띄우려면 `chrome.debugger`의 `Runtime.evaluate`를 `userGesture: true`로 실행해 제스처를 대신해야 하는데(`html_video_element_picture_in_picture.cc`는 사용자 제스처나 PiP 요청 토큰이 없으면 `NotAllowedError`), Chrome에 디버깅 안내가 뜨고 아래 오픈소스 후보도 안정성·라이선스가 검증되지 않아 넣지 않았습니다. 최소화할 때는 Chrome 미디어 컨트롤의 PiP 버튼이나 확장 단축키(예: Alt+P)로 수동 전환합니다.

### 검토한 오픈소스 확장 (채택 안 함)

| 후보 | 공식 사이트·설치 | GitHub 저장소 | 라이선스 | 최근 푸시 | 채택 안 한 이유 |
| --- | --- | --- | --- | --- | --- |
| Automatic Picture-in-Picture (apotenza92) | https://chromewebstore.google.com/detail/automatic-picture-in-pict/dmjccoaplbldlhhljlcldhaciadfhkcj | https://github.com/apotenza92/chrome-auto-pip | 미선언(LICENSE 없음) | 2027-01-01 | 탭 전환만 처리, 라이선스 확인 불가 |
| Better Auto PiP (seanharsh) | https://chromewebstore.google.com/detail/better-auto-pip/fhlnhgbimopgpeemkifjgeepoinamikl | https://github.com/seanharsh/better-auto-pip | MIT | 2026-12-16 | 탭 전환·Vivaldi 패널만 처리 |
| Auto Video PiP (irumvag) | https://github.com/irumvag/auto-video-pip | https://github.com/irumvag/auto-video-pip | MIT | 2026-12-14 | 개발자 모드 저장소 설치만, 상단 프레임은 Chrome 내장 Auto PiP 의존 |
| Auto-Picture-in-Picture (hong-tm) | https://greasyfork.org/zh-CN/scripts/516762-auto-picture-in-picture | https://github.com/hong-tm/Auto-Picture-in-Picture | MIT | 2026-12-08 | Tampermonkey 필요, 문서에 최소화는 제스처 뒤 1회만 동작한다고 명시 |
| picture-in-picture-chrome-extension (FahadBinHussain) | https://github.com/FahadBinHussain/picture-in-picture-chrome-extension | https://github.com/FahadBinHussain/picture-in-picture-chrome-extension | Apache-2.0 | 2026-11-11 | 저장소 설치만, `requestPictureInPicture()` 직접 호출은 제스처 만료 후 차단 |
| Dandelion (Ryan-the-hito) | https://github.com/Ryan-the-hito/Dandelion/releases | https://github.com/Ryan-the-hito/Dandelion | GPL-3.0 | 2026-03-21 | 저장소 설치, 제스처 만료 뒤 실패를 README에 명시 |
| Auto PiP (4uthen7) | https://github.com/4uthen7/Auto-PiP | https://github.com/4uthen7/Auto-PiP | MIT | 2026-02-12 | 저장소 설치, 제스처 없으면 `autopictureinpicture` 속성에 위임(최소화 미동작) |
| pi-youtube-player (CinloDev) | https://github.com/CinloDev/pi-youtube-player | https://github.com/CinloDev/pi-youtube-player | MIT | 2026-12-23 | `chrome.debugger` userGesture로 PiP는 되지만 YouTube Music 로컬 브리지 전용 |
| Watch Console (rokyh459) | https://github.com/rokyh459/YT-Tracker-Ads-Blocker-Extenction | https://github.com/rokyh459/YT-Tracker-Ads-Blocker-Extenction | 미선언(LICENSE 없음) | 2026-12-23 | 포커스 이탈(최소화 포함) PiP를 `chrome.debugger`로 구현했지만 라이선스 확인 불가, YouTube 전체 확장 |

## 진단·기록

두 감시 프로그램 모두 유튜브 창 판정 결과(`youtube window matched`), 제목에 YouTube가 들어가는데 유튜브 창으로 판정되지 않은 창(`youtube-like window title not matched`), 창을 못 찾음(`youtube window not found`)을 자기 로그에 남깁니다.

- `youtube-ad-skip.ps1`: `tmp/logs/youtube-ad-skip.log`에 건너뛰기와 비슷하지만 규칙에 맞지 않는 버튼 이름, 건너뛰기 버튼 누름·실패를 남깁니다. `-Diagnose`는 버튼을 누르지 않고 보이는 창 제목과 유튜브 창 판정, 버튼 이름, 미디어 세션을 출력합니다.
- `youtube-auto-resume.ps1`: `tmp/logs/youtube-auto-resume.log`에 실제 시도 경로를 남깁니다 — `path=smtc-resumed`(SMTC 재생으로 해제), `path=dialog-clicked`(전면 창에서 `예`/`Yes` 버튼 클릭), `path=background-skipped`(배경 창이라 클릭하지 않음), `path=dialog-not-found`(전면 창이지만 확인 버튼을 못 찾음, 비슷한 버튼 이름 포함), `path=dialog-click-failed`(버튼 클릭 실패). 비활성 탭 광고 일시정지 재개는 `youtube ad paused: path=smtc-resumed`로 남깁니다. `-Diagnose`는 버튼을 누르지 않고 보이는 창 제목과 유튜브 창 판정, 이어서 시청 팝업 문구(`resume prompt: FOUND [...]`), `예`/`Yes` 버튼 이름(`[RESUME-CONFIRM]`), 미디어 세션 상태를 출력합니다.
- 한 번만 검사할 때는 두 스크립트 모두 `-Once`를 씁니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools\silent-hub\youtube\youtube-ad-skip.ps1 -Diagnose
powershell -NoProfile -ExecutionPolicy Bypass -File tools\silent-hub\youtube\youtube-auto-resume.ps1 -Diagnose
```
