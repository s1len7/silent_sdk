# PEGATRON BYT-T1

- 제조사: [페가트론(PEGATRON)](https://www.pegatroncorp.com/)
  - 국내 유통: 인텍앤컴퍼니
- 모델명: [BYT-T1](https://prod.danawa.com/info/?pcode=3336855#bookmark_product_information) (Mini-ITX 메인보드, CPU 온보드)
  - [19V 어댑터 포함 모델](https://prod.danawa.com/info/?pcode=3336831#bookmark_product_information)
- 지원OS: Ubuntu Server 24.04 LTS (64-bit)

| 항목 | 사양 |
| --- | --- |
| 폼팩터 | Mini-ITX (17.0 x 17.0cm) |
| CPU | Intel Pentium J2900 온보드 (Bay Trail, 4코어, 2.41GHz / 최대 2.67GHz, TDP 10W) |
| RAM | DDR3L 1333MHz 노트북용(SO-DIMM) 1슬롯 (최대 4GB) |
| 저장장치 | SATA 3Gbps x1 |
| 확장 슬롯 | PCIe x1 x1 |
| 디스플레이 출력 | HDMI, D-SUB, LVDS |
| LAN | 1Gbps |
| 오디오 | Realtek ALC662 (5.1채널) |
| 전원 | DC 19V 3.42A 어댑터 (19V 모델) |


## 기능

- 전체 Setup 없음 (`scripts/setup_tailscale.sh`로 Tailscale 설치·로그인만 자동화)

### Tailscale

- [Tailscale](https://tailscale.com) 클라이언트 설치와 tailnet 로그인 ([GitHub](https://github.com/tailscale/tailscale), 라이선스 BSD-3-Clause)
- Setup: [scripts/setup_tailscale.sh](scripts/setup_tailscale.sh) (공식 apt 저장소 `pkgs.tailscale.com` 등록 후 `tailscale` 설치, `tailscaled` 서비스 실행, 로그인)
  - 다시 실행 시: `tailscale` 패키지가 설치돼 있고 `tailscaled`가 실행 중이고 로그인돼 있으면 건너뜀 (`SKIP_EXIT=3`)
- 로그인: `.env`의 `TS_AUTHKEY`가 있으면 그 키로 자동 로그인, 없으면 터미널에 뜬 URL을 브라우저에서 열어 로그인 ([.env.example](.env.example) 참고)
  - 키도 터미널도 없으면 로그인만 건너뜀 (SKIP). 나중에 `sudo tailscale up`으로 로그인
- 업데이트는 apt로 받음 (`sudo apt update && sudo apt upgrade`)

