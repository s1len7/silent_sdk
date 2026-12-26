# Samsung Galaxy A25 5G (SM-A256N)

- 제조사: [Samsung](https://www.samsung.com/)
- 모델명: SM-A256N (Galaxy A25 5G)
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

- [PhoneBox](https://github.com/ersinkoc/phonebox) 클라이언트 설치, desktop·NAS 서버와 Wi-Fi 페어링 완료
  - 홈 화면 모드, 세로 화면, 위례 날씨, 12시간제
  - 다시 실행 시: 앱 설치와 페어링은 수동

### AndroidMic 마이크

- [AndroidMic](https://github.com/teamclouday/AndroidMic) 2.2.12 설치, desktop PC 마이크로 사용
  - 마이크·알림·로컬 네트워크 권한 허용, Wi-Fi TCP로 desktop에 연결
  - desktop 쪽은 VB-CABLE 가상 장치를 쓰고, PC 앱 출력은 `CABLE Input`, 방화벽 규칙은 `AndroidMic LAN`
  - 폰 소리가 PC의 `CABLE Input`까지 닿는 것은 확인함. 다른 앱이 마이크로 쓸 `CABLE Output` 레벨은 0이라 desktop 재부팅 뒤 확인이 남음 (2026-12-25)
  - OpenUltron 셋업이 desktop 기본 출력을 가상 케이블로 바꿔놓지 않게 [setup-audio.ps1](../desktop/scripts/setup-audio.ps1)이 그 단계 앞뒤로 적어두고 되돌림
  - 다시 실행 시: 앱 설치와 연결 설정은 수동

### Sunshine 확장 모니터

- desktop [Sunshine](../desktop/README.md#sunshine-폰-확장-모니터) 서버에 [Artemis](https://github.com/ClassicOldSong/moonlight-android) 클라이언트로 붙어 세로 확장 모니터로 시험 중
  - 가상 모니터 해상도는 `354x768`, 소리는 폰이 아니라 PC에서만 나게 함
  - 다시 실행 시: 앱 설치와 페어링은 수동

### Ava Pro 음성 비서 (시험)

- [Ava Pro](https://github.com/knoop7/ava-pro) 0.7.8 시험 설치, 호출어는 Hey Jarvis
  - 블루투스 프록시는 버그로 끈 상태
  - 다시 실행 시: 앱 설치와 권한 설정은 수동


### Telegram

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
