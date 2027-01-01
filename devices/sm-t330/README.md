# Samsung Galaxy Tab 4 8.0 (SM-T330)

- 제조사: [Samsung](https://www.samsung.com/)
- 모델명: SM-T330 (Galaxy Tab 4 8.0)
- 별칭: 갤럭시탭4, 갤탭4, Galaxy Tab 4 8.0
- 지원OS: Android 5.1.1

| 항목 | 사양 |
| --- | --- |
| CPU | Qualcomm Snapdragon 400, Quad-core 1.2 GHz |
| GPU | Adreno 305 |
| RAM | 1.5GB |
| 저장 공간 | 16GB, microSDXC 슬롯 |
| 디스플레이 | 8.0인치 TFT, 800 x 1280 |
| 배터리 | 4450 mAh |

## 기능

- 전체 Setup 없음 (앱 설치는 수동, Wi-Fi 페어링만 스크립트로 자동화)

### Tailscale

- [Tailscale](https://tailscale.com/) 1.62.0-tcc950c079-ge765ec3ecbe 설치, tailnet 장비명 `samsung-sm-t330`으로 연결 완료 (2026-12-27)
- 최신판은 Android 8.0 이상이 필요해 Play 스토어에서 설치할 수 없어, Android 5.1을 지원하는 마지막 버전인 1.62.0을 [APKMirror](https://www.apkmirror.com/apk/tailscale-inc/tailscale/tailscale-1-62-0-tcc950c079-ge765ec3ecbe-release/tailscale-1-62-0-tcc950c079-ge765ec3ecbe-2-android-apk-download/)에서 받아 desktop USB adb로 설치
- 다시 설치할 때: 같은 버전 APK를 받아 `adb install -r`로 설치, 로그인은 기기 화면에서 직접 수행

### PhoneBox 클라이언트

- Setup: [scripts/setup-phonebox-pairing.ps1](scripts/setup-phonebox-pairing.ps1) (desktop PhoneBox 에이전트에서 Wi-Fi 페어링 코드를 발급해 기기 화면 확인 코드 대조와 승인까지 자동화, `-Serial <adb serial>` 필요)
  - [PhoneBox](https://github.com/ersinkoc/phonebox) 0.11.6 클라이언트 설치, Wi-Fi 페어링 완료
  - 홈 화면 모드 사용, 기기 재시작 시 기본 홈 앱으로 실행
  - 실행 전제: desktop에서 실행, desktop PhoneBox 에이전트와 adb 필요, 태블릿 USB 연결 필요
  - WebView 95라 위젯 크기 조절 제한
  - Android 7 이상이 필요한 앱은 설치 불가
  - 다시 실행 시: 페어링 코드를 새로 발급해 다시 페어링, 앱 설치는 수동
