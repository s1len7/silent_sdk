# 유튜브 공용 모듈

PhoneBox와 silent-tray가 함께 쓰는 유튜브 제어 모듈입니다.

## 파일

- `youtube-singleton.ps1`: 유튜브 탭 싱글톤 재생·일시정지·종료. 이미 열린 탭이 있으면 그 탭으로 이동해 재생하고, 없을 때만 설정된 주소를 새로 엽니다. 일시정지는 화면을 건드리지 않습니다.
- `youtube-ad-skip.ps1`: 광고 건너뛰기 버튼이 나타날 때 자동으로 눌러 주는 감시 프로그램입니다. silent-tray 메뉴 `⏭ YouTube 광고 스킵`에서 켜고 끕니다. 못 건너뛰는 광고는 그대로 재생됩니다. 버튼 클릭(UIAutomation Invoke)은 Chrome 창을 전면으로 끌어올려 키보드 포커스를 뺏으므로, 광고 건너뛰기는 유튜브 창이 이미 전면일 때만 누릅니다. "동영상이 일시중지되었습니다. 이어서 시청하시겠어요?" 프롬프트는 예 버튼을 누르지 않고 미디어 세션 재생으로 이어서 재생하므로 포커스가 바뀌지 않습니다.

## 설정

재생 주소와 광고 스킵 설정은 `tools/silent-tray/tray-config.json`의 `youtube` 항목에서 바꿀 수 있습니다. `youtube.adSkip.enabled`가 켜져 있으면 트레이와 함께 광고 스킵 감시가 자동으로 시작하고, 확인 간격은 `youtube.adSkip.pollSeconds`입니다. 이어서 시청 프롬프트 자동 재생은 `youtube.resumePrompt.enabled`로 켜고 끄고, 재시도 간격은 `youtube.resumePrompt.retrySeconds`(기본 10초)입니다. 동작 기록은 `youtube-ad-skip.log`에 남습니다.
