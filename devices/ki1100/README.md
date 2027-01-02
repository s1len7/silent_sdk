# GiGA Genie 3 (ki1100)

- KT 기가지니3(지니 TV 셋톱박스 3)의 장비 정보와 활용 기록 문서입니다.
- 모델명: ki1100 (추정, 실물 미확인)
- 운영체제: Android TV 11
- 블루투스: 5.0, 이름 `GiGA Genie 3_E3B1`
- 제약: KT 인터넷 서비스 고객 전용이며 유선 인터넷과 기기 인증이 필요합니다. 현재 인터넷과 TV 화면이 없는 상태입니다.

## 사양

모델명 ki1100은 추정이며 실물 확인이 없습니다. 아래는 KT 공식 안내의 지니 TV 셋톱박스 3(구. 기가지니3) 사양만 적었습니다.

| 항목 | 값 |
| --- | --- |
| 모델명 | KI1100 / KI1101 (추정, 실물 미확인), 제조사 가온미디어 |
| CPU | VS680 |
| RAM | 3GB |
| 저장공간 | Flash 16GB |
| OS | Android TV 11 |
| 블루투스 | 5.0 |
| 포트 | S/PDIF 제공 (그 밖의 포트는 공식 안내에서 미확인) |
| 스피커 출력 | 15W |
| 기타 | 지니어시스턴트·가전제어 학습기능·시계 LED·Dolby Vision 제공, 블루투스 리모컨(음성검색 지원) |
| 크기·무게 | 133 x 133 x 174.5mm, 980g |
| GPU·네트워크·마이크·전원 | 공식 안내에서 미확인 |

출처: [KT 상품 안내](https://m.product.kt.com/static/prodetail/1163/mobile/m_htmlUploadType_20230523155212.html)

## 현재 용도 (브릿지는 pi4-display와 A25에 설치, 기가지니에는 설치 없음)

- 설치 위치: 브릿지 프로그램은 pi4-display에 설치했고, 이 기가지니에는 아무것도 설치하지 않았습니다. 기가지니는 블루투스 스피커로만 씁니다. (2027-01-01 실측)
- pi4-display 블루투스 연결 + DLNA 렌더러 다리로 Home Assistant 스피커로 사용합니다.
- 다리 프로그램: [gmrender-resurrect](https://github.com/hzeller/gmrender-resurrect) (GPL-2.0, 공식 사이트는 GitHub 저장소)
- HA 엔티티: `media_player.bluetooth_speaker`
- TTS 공지와 시계알람 음성 안내 재생을 실기로 확인했습니다.
- 설치 모듈: [devices/pi4-display](../pi4-display/README.md)의 bluetooth-speaker-bridge
- YAACC 경로 (2027-01-02 실측): 설치 위치는 A25(SM-A256N)이며 YAACC 6.1.0을 설치했고, 이 기가지니에는 아무것도 설치하지 않았습니다. YAACC 렌더러를 켜면 HA `dlna_dmr`로 `media_player.yaacc`가 발견·추가되고, A25와 블루투스 페어링 후 HA TTS "알람입니다" 재생을 실기로 확인했습니다.
- 시계알람 자동화 대상에 pi4(`media_player.bluetooth_speaker`)와 YAACC(`media_player.yaacc`) 둘 다 포함돼 있습니다. 블루투스는 한 번에 한 기기만 연결되므로 실제로 소리 나는 쪽은 연결된 쪽입니다.
- YAACC 시험 중 pi4 재연결 서비스를 중지한 상태이며, 복구 여부는 미정입니다.

## 확인된 한계

- 마이크: 통화용 프로필(HFP/HSP)을 광고하지 않아 블루투스 마이크를 쓸 수 없습니다.
- Windows 직결: 인텔 블루투스와 BARROT 5.4 동글 모두 A2DP 재생 연결을 거부합니다. 폰에서는 정상 재생됩니다.
- SDK: KT API Link 개인 가입이 막혀 있고(파트너 전용) 개발키를 받을 수 없습니다. 2027-01-01에 문의 메일을 보냈고 답변 대기 중입니다.

## 디렉터리 구조

```text
ki1100/
├── README.md
├── AGENTS.md
├── CLAUDE.md
└── GEMINI.md
```
