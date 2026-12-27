# Xiaomi Mi Pad 4

- 제조사: [Xiaomi](https://www.mi.com/)
- 모델명: MI PAD 4
- 지원OS: Android 8.1.0

| 항목 | 사양 |
| --- | --- |
| CPU | Qualcomm Snapdragon 660, Octa-core 2.2 GHz |
| GPU | Adreno 512 |
| RAM | 4GB |
| 저장 공간 | 64GB |
| 디스플레이 | 8.0인치 IPS, 1200 x 1920 |
| 배터리 | 6000 mAh |
| 카메라 | 후면 13MP, 전면 5MP |

## 기능

- 전체 Setup 없음 (앱 설치는 수동)

### PhoneBox 클라이언트

- [PhoneBox](https://github.com/ersinkoc/phonebox) 0.11.6 클라이언트 설치, Wi-Fi 페어링 완료
  - 홈 화면 모드 사용, 기기 재시작 시 기본 홈 앱으로 실행
  - WebView 129라 위젯 크기 조절 가능

### Frigate CCTV 카메라

- [Android IP Camera](https://github.com/DigitallyRefined/android-ip-camera) 0.24.0 설치, 후면 카메라 스트림을 NAS Frigate에 `mipad4`로 등록해 녹화
  - 인증과 TLS, RTSP, 부팅 시 자동 시작 켬, OpenTunnel과 ONVIF 끔
  - 마이크와 위치 권한 거부, 저장소 권한은 Android 8에서 앱이 필수로 요구해 허용
  - 영상 스트림은 전면·후면 중 선택한 1개만 송출
  - 영상 방향은 기본값(회전 없음)으로 둠. 이 앱은 센서 방향을 무시하고 수동 회전만 적용하므로 시스템 자동 회전과 연동되지 않음. 방향을 바꾸려면 웹 제어판이나 `rotate=<각도>` 제어로 카메라별 회전값을 설정함
  - 다시 실행 시: 앱 설정과 Frigate 등록은 수동

### Telegram

- Telegram 앱을 설치하고 로그인해 둡니다.
- 설치: [Google Play](https://play.google.com/store/apps/details?id=org.telegram.messenger)


### Tailscale

- Tailscale 1.106.7 설치·로그인 완료 (2026-12-27, Google Play 원격 설치). tailnet 이름은 `mi-pad-4`입니다.
- 다시 설치할 때: [Google Play](https://play.google.com/store/apps/details?id=com.tailscale.ipn)에서 설치하고 로그인합니다.
