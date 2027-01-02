# Samsung Galaxy A25 5G (SM-A256N)

- 제조사: [Samsung](https://www.samsung.com/)
- 모델명: SM-A256N (Galaxy A25 5G)
- 별칭: 갤럭시 A25 5G, a25, A25
- 지원OS: Android 17

| 항목 | 사양 |
|---|---|
| CPU | Exynos 1280 (5nm), Octa-core 2x2.4GHz Cortex-A78 + 6x2.0GHz Cortex-A55 |
| GPU | Mali-G68 |
| RAM | 6GB |
| 저장공간 | 128GB, microSD 최대 1TB (SIM 슬롯 공유) |
| OS | Android 17 |
| 디스플레이 | 6.5인치 Super AMOLED, 1080x2340 FHD+, 120Hz, 최대 1000니트 |
| 후면 카메라 | 50MP OIS + 8MP 초광각 + 2MP 접사, 4K@30fps |
| 전면 카메라 | 13MP |
| 배터리 | 5000mAh, 25W 고속 충전 |
| 연결 | 5G Sub6, Wi-Fi 802.11a/b/g/n/ac, USB Type-C 2.0, 3.5mm 이어폰 단자 |
| 무게 | 197g |
| 공식 사양 | https://www.samsung.com/sec/support/model/SM-A256NZYAKOO |


## 기능

- 전체 Setup 없음 (앱 설치는 수동)

### PhoneBox 클라이언트

- Setup: 없음 (수동 설치, 모듈 미작성)
- [PhoneBox](https://github.com/ersinkoc/phonebox) 클라이언트 설치, desktop·NAS 서버와 Wi-Fi 페어링 완료
  - 홈 화면 모드, 세로 화면, 위례 날씨, 12시간제
  - 다시 실행 시: 앱 설치와 페어링은 수동

### AndroidMic 마이크

- Setup: 없음 (수동 설치, 모듈 미작성)
- [AndroidMic](https://github.com/teamclouday/AndroidMic) 2.2.12 설치, desktop PC 마이크로 사용
  - 마이크·알림·로컬 네트워크 권한 허용, Wi-Fi TCP로 desktop에 연결
  - desktop 쪽은 VB-CABLE 가상 장치를 쓰고, PC 앱 출력은 `CABLE Input`, 방화벽 규칙은 `AndroidMic LAN`
  - 폰 소리가 PC의 `CABLE Input`까지 닿는 것은 확인함. 다른 앱이 마이크로 쓸 `CABLE Output` 레벨은 0이라 desktop 재부팅 뒤 확인이 남음 (2026-12-25)
  - OpenUltron 셋업이 desktop 기본 출력을 가상 케이블로 바꿔놓지 않게 [setup-audio.ps1](../desktop/scripts/setup-audio.ps1)이 그 단계 앞뒤로 적어두고 되돌림
  - 다시 실행 시: 앱 설치와 연결 설정은 수동

### Sunshine 확장 모니터

- Setup: 없음 (수동 설치, 모듈 미작성)
- desktop [Sunshine](../desktop/docs/setup-network.md#sunshine-폰-확장-모니터) 서버에 [Artemis](https://github.com/ClassicOldSong/moonlight-android) 클라이언트로 붙어 세로 확장 모니터로 시험 중
  - 가상 모니터 해상도는 `354x768`, 소리는 폰이 아니라 PC에서만 나게 함
  - 다시 실행 시: 앱 설치와 페어링은 수동

### Ava Pro 음성 비서 (시험)

- Setup: 없음 (수동 설치, 모듈 미작성)
- [Ava Pro](https://github.com/knoop7/ava-pro) 0.7.8 시험 설치, 호출어는 Hey Jarvis
  - 블루투스 프록시는 버그로 끈 상태
  - 다시 실행 시: 앱 설치와 권한 설정은 수동


### YAACC DLNA 렌더러 (기가지니3 스피커 다리)

- Setup: 없음 (수동 설치, 모듈 미작성)
- [YAACC](https://github.com/tobexyz/yaacc-code) 6.1.0 설치 (2027-01-02, GPL-3.0-only, [F-Droid](https://f-droid.org/packages/de.yaacc/))
  - UPnP server 토글과 media receiver를 켜면 Home Assistant `dlna_dmr`로 발견돼 `media_player.yaacc`로 등록됨
  - 기가지니3와 블루투스 페어링 후 HA TTS 재생을 실기로 확인함 (2027-01-02). 기가지니에는 아무것도 설치하지 않았고, YAACC는 이 A25에 설치함
  - 시계알람 자동화 대상에 포함됨 (pi4 경로 `media_player.bluetooth_speaker`와 둘 다 대상)
  - UPnP server 토글이 꺼지면 렌더러에 AVTransport가 없어 HA 재생이 거부됨. 토글을 켠 상태로 유지할 것
  - 배터리 최적화 예외로 등록해 둠
  - 다시 실행 시: 앱 설치와 토글·페어링은 수동

### Telegram

- Setup: 없음 (Google Play에서 수동 설치)
- 다시 실행 시: 해당 없음 (수동 설치)
- Telegram 앱을 설치하고 로그인해 둡니다.
- 설치: [Google Play](https://play.google.com/store/apps/details?id=org.telegram.messenger)

## OpenUltron Android 앱

- 원본 배포처: [Ultron Android 1.0.4 시험 버전 릴리스](https://github.com/codeWithNitish01/OpenUltron/releases/tag/android-v1.0.4-test)
- APK 직접 다운로드: [Ultron-1.0.4-test-arm64.apk](https://github.com/codeWithNitish01/OpenUltron/releases/download/android-v1.0.4-test/Ultron-1.0.4-test-arm64.apk)
- 폰 카메라로 아래 QR을 찍으면 APK 다운로드가 시작됩니다.

![Ultron APK 다운로드 QR](ultron-apk-qr.png)

### AI Edge Gallery 포크 (젬마 서버)

- 앱: [edge-galery-api](https://github.com/albertosena/edge-galery-api) 포크 APK. Google AI Edge Gallery에 로컬 API 서버를 붙인 버전입니다.
- 모델: Gemma 4 E2B (시험용). E4B는 속도 확인 후 검토합니다.
- 서버: 앱에서 Local API Server 켜기. 주소 `http://galaxy-a25-5g:8080/v1`, OpenAI 호환입니다.
- 실측 (2026-12-27): 따뜻할 때 1.6~6.1초, 식으면 첫 응답 35~51초. 스트리밍 됩니다.
- 음성인식: 이 기기에서 unavailable. 젬마 대화는 텍스트로 합니다.
- 도구 호출: 정식 기능 없음. 중간 다리(브릿지)로 형식 시험 통과, 실제 시각 답 확인했습니다.
- 세팅 방향: 모델 깨워 두기(주기 호출), 답 길이 제한, 스트리밍으로 체감 속도 확보. AI 스피커 수준이 목표입니다.
- 울트론 두뇌 확정 (2026-12-27): FreeLLMAPI (OmniRoute 경유 `freellmapi/auto`). 시각 도구 호출 확인, 1.7~5.5초. 젬마는 오프라인 예비.
- 젬마 보류 (2026-12-27): A25 LLM 서버에 도구 호출 기능이 없어 시각·날씨·알람 같은 실시간 답을 못 합니다. 직접 물으면 모른다고 답하고, 울트론 경유에서는 시각을 지어낸 사례가 있습니다. 중간 다리를 만들면 가능하지만 부품이 늘어 보류합니다.
- 추후 검토: 앱 수정이나 다른 오픈소스 연계로 젬마 도구 호출 기능을 붙일 수 있는지 검토할 것. 후보는 중간 다리 서버, 앱 포크 PR, MCP 연계입니다.
- 결정 (2026-12-27): 울트론-HA 연동만 합니다. HA가 desktop GPU를 쓰는 방향과 클라우드 폴백은 보류합니다.
