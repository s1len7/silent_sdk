# silent-gcp-1

- 제조사: [Google Cloud](https://cloud.google.com/)
- 모델명: Compute Engine Always Free 인스턴스
  - [Compute Engine 무료 티어 안내](https://cloud.google.com/products/compute)
- 지원OS: Ubuntu 24.04.5 LTS
- 상태: RUNNING (2026-12-24 생성 완료)

| 항목 | 사양 |
| --- | --- |
| 인스턴스 이름 | silent-gcp-1 |
| 머신 타입 | e2-micro (Always Free) |
| CPU | 공유 vCPU 2개 |
| RAM | 1GB |
| 저장장치 | 표준 영구 디스크(pd-standard) 30GB, 스냅샷 일정 없음 |
| 리전 | 오리건(us-west1), 존 us-west1-a |
| 네트워크 | 듀얼스택, 외부 IPv4 없음, 외부 IPv6 있음, 송신 월 1GB까지 무료 |
| 태그·서비스 계정 | 네트워크 태그 iap-ssh, 서비스 계정 없음 |

## 접속

- SSH는 공개 포트를 열지 않고 [IAP TCP 포워딩](https://docs.cloud.google.com/iap/docs/using-tcp-forwarding)으로만 접속
  - 방화벽은 IAP 대역(35.235.240.0/20)에서 tcp:22만 허용하는 구성
  - 콘솔 SSH 버튼 또는 `gcloud compute ssh silent-gcp-1 --tunnel-through-iap` 사용
  - 2026-12-24 콘솔 SSH 버튼(IAP 경유) 접속 성공 확인
- 외부 IPv4가 없어 일반 SSH 주소로는 접속할 수 없음. 외부 IPv4를 붙이면 시간당 0.005달러(월 약 3.65달러)가 과금되므로 붙이지 않음
- Tailscale 1.106.6 설치, 기기 이름 silent-gcp-1, 2026-12-24 tailnet 연결 성공
  - Tailscale 호스트명 silent-gcp-1로 접속 (주소 실물은 기록하지 않음)
  - 외부 IPv4 없이 외부 IPv6만으로 연결됐고 UDP도 열려 있음 (netcheck: IPv4 no addr, IPv6 yes, Nearest DERP Seattle)
  - Muse VM에서 tailnet 경유 SSH 배너 응답까지 확인함. tailnet 접속 가능

## 기능

- 전체 Setup 없음 (`scripts/setup_tailscale.sh`로 Tailscale 설치·로그인만 자동화)

### Tailscale

- [Tailscale](https://tailscale.com) 클라이언트 설치와 tailnet 로그인 ([GitHub](https://github.com/tailscale/tailscale), 라이선스 BSD-3-Clause)
- Setup: [scripts/setup_tailscale.sh](scripts/setup_tailscale.sh) (공식 apt 저장소 `pkgs.tailscale.com` 등록 후 `tailscale` 설치, `tailscaled` 서비스 실행, 로그인)
  - 다시 실행 시: `tailscale` 패키지가 설치돼 있고 `tailscaled`가 실행 중이고 로그인돼 있으면 건너뜀 (`SKIP_EXIT=3`)
- 로그인: `.env`의 `TS_AUTHKEY`가 있으면 그 키로 자동 로그인, 없으면 터미널에 뜬 URL을 브라우저에서 열어 로그인 ([.env.example](.env.example) 참고)
  - 키도 터미널도 없으면 로그인만 건너뜀 (SKIP). 나중에 `sudo tailscale up`으로 로그인
- 업데이트는 apt로 받음 (`sudo apt update && sudo apt upgrade`)

## 참고

- 콘솔: [console.cloud.google.com](https://console.cloud.google.com/)
  - 인스턴스: 메뉴 → Compute Engine → VM 인스턴스
  - 청구 확인: 메뉴 → 결제 → 보고서

### 무료 한도와 주의

- e2-micro 무료는 오리건(us-west1)·아이오와(us-central1)·사우스캐롤라이나(us-east1) 리전에서만 적용됨. 다른 리전에 만들면 전액 과금
- 디스크는 표준 영구 디스크(pd-standard) 30GB까지만 무료. 콘솔 기본값인 pd-balanced는 과금되므로 만들 때 종류를 확인할 것
- 송신은 월 1GB까지만 무료. 트래픽이 많은 용도로 쓰지 않음
- 무료 티어는 활성 결제 계정이 있어야 유지됨. 무료 범위를 넘는 사용분은 등록된 결제수단으로 청구되므로 예산 알림을 걸어 둘 것
  - 예산 알림 silent-gcp-monthly-1usd, 금액 0원, 50%/90%/100% 도달 시 이메일 알림 설정 완료
- 생성 화면 예상가 US$6.11은 Always Free 할인이 반영되지 않은 정가 표시임. 실제 청구 0달러 여부는 생성 24시간 뒤 청구 보고서로 확인 예정
- 결제 계정 ID와 카드 정보는 저장소와 채팅에 넣지 않음

### 미확인 항목

- 실제 청구 0달러 여부 (생성 24시간 뒤 청구 보고서 확인 예정)
