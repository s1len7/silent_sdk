# GiGA Genie 2 (ct1102)

- KT 기가지니2의 장비 정보와 활용 기록 문서입니다.
- 모델명: CT1102 (UPnP 설명서로 확정)
- 운영체제: Android TV OS 미지원 (KT 공식 안내), 세부 OS 버전 미확인
- 네트워크 주소: `<lan-address>` (실주소는 공개 저장소에 적지 않음)

## 사양

아래는 KT 공식 사용설명서(CT1101)와 KT 공식 상품 안내만으로 적었습니다. 이 개체는 CT1102이며, 설명서 모델과 다를 수 있습니다.

| 항목 | 값 |
| --- | --- |
| 모델명 | CT1102 (CT1101과 같은 기가지니2 계열, KT 공식 안내), 제조사 가온미디어 |
| OS | Android TV OS 미지원, 세부 OS 버전 미확인 |
| 네트워크 | RJ-45 이더넷 10/100/1000Mbps |
| 블루투스 | 4.1 / Class I |
| 포트 | HDMI out x1, S/PDIF out x1, USB 2.0 x1 (500mA), RJ-45 x1 |
| 영상출력규격 | NTSC |
| 크기·무게 | 122.5 x 125 x 167mm, 950g |
| 전원 | 입력 AC 200-240V, 50/60Hz, 1.0A / 출력 DC 12V, 2.0A |
| CPU·RAM·저장공간·스피커·마이크 | 공식 안내에서 미확인 |

출처: [KT 기가지니2 사용설명서(CT1101)](https://m.product.kt.com/static/etc/download/KT_GIGA_Genie_2_CT1101.pdf), [KT 상품 안내](https://product.kt.com/static/prodetail/1163/mobile/m_htmlUploadType_20240703094348.html)

## 확인된 한계 (2026-12-30~31 실측)

- DLNA 렌더러(`olleh tv`)는 살아 있으나 AVTransport 명령을 `501 Action Failed`로 거부해 스피커로 쓸 수 없습니다.
- 블루투스 스피커 연결은 거리 문제로 시험하지 못했습니다.
- 개발자모드 발화에 기가지니가 대답은 하면서 개발자모드를 몰랐습니다. 기능이 내려간 것으로 판단합니다.
- SDK: KT API Link 개인 가입이 막혀 있고(파트너 전용) 개발키를 받을 수 없습니다. 2027-01-01에 문의 메일을 보냈고 답변 대기 중입니다.

## 디렉터리 구조

```text
ct1102/
├── README.md
├── AGENTS.md
├── CLAUDE.md
└── GEMINI.md
```
