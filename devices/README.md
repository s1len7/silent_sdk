# devices

장비별 설정 자동화 폴더다. 장비마다 폴더 하나에 `README.md`, `AGENTS.md`, 설치 스크립트가 있으며, 공용 라이브러리는 [tools/shared/](../tools/shared/README.md), Claude Code 훅은 [tools/claude-hooks/](../tools/claude-hooks/README.md)에 둔다. 장비별 스크립트가 함께 참조하는 잔여 파일만 [_shared/](_shared/README.md)에 둔다.

## Windows 데스크탑·노트북·특수 장비

- [desktop](desktop/README.md) — Windows 10 이상 데스크탑
- [generic-windows](generic-windows/README.md) — Windows 10 이상 (일반 PC용, 최소 설치)
- [thinkpad-s2-2g](thinkpad-s2-2g/README.md) — Lenovo ThinkPad S2 2G(2nd Gen), Windows 10 Pro
- [550xda](550xda/README.md) — Samsung 550XDA, Windows 10 Pro Education
- [titan-s260](titan-s260/README.md) — SAM4S TITAN-S260 POS, Windows 10 IoT LTSC 2021
- [x79-pro](x79-pro/README.md) — X79_PRO V2.21 (Xeon E5-2650), Windows 11 Pro 21H2
- [asus-b85m-g](asus-b85m-g/README.md) — ASUS B85M-G (i3-4150), Windows 10 Home

## Linux · SBC · 서버 · 클라우드

- [generic-ubuntu](generic-ubuntu/README.md) — Ubuntu/Debian 계열 (일반 PC용, 최소 설치)
- [pi4-display](pi4-display/README.md) — Raspberry Pi 4 (8GB), RPi OS Desktop 64-bit
- [pi4-2gb](pi4-2gb/README.md) — Raspberry Pi 4 (2GB), RPi OS **Lite** 64-bit
- [byt-t1](byt-t1/README.md) — PEGATRON BYT-T1 (Pentium J2900), Ubuntu Server 24.04
- [jetson-nano-b01](jetson-nano-b01/README.md) — NVIDIA Jetson Nano B01, JetPack 4.6.6
- [b150m-am2](b150m-am2/README.md) — ASUS B150M-A/M.2, Proxmox VE 9 + Ubuntu VM 2개
- [ds218plus](ds218plus/README.md) — Synology DS218+ NAS, DSM 7, Container Manager
- [silent-oracle-1](silent-oracle-1/README.md) — Oracle Cloud Always Free VM (1GB, Ubuntu 24.04, 서울)
- [silent-gcp-1](silent-gcp-1/README.md) — Google Cloud Always Free VM (1GB, Ubuntu 24.04, 오리건)
- [muse](muse/README.md) — Muse VM (클라우드 관리형, Ubuntu 24.04, 전체 설치 없음)
- [cloudflare-worker](cloudflare-worker/README.md) — Cloudflare Workers + D1 서버리스 (AgentPeerChat)
- [kakao-bots](kakao-bots/README.md) — 카카오톡 채널봇·단톡봇 운영 기록 (장비 아님)

## macOS · Android · 주변기기 · 공용

- [imac-27-2019](imac-27-2019/README.md) — Apple iMac Retina 5K 27-inch (2019), macOS Sequoia 15
- [sm-t330](sm-t330/README.md) — Samsung Galaxy Tab 4 8.0 (SM-T330), Android 5.1.1
- [mi-pad-4](mi-pad-4/README.md) — Xiaomi Mi Pad 4, Android 8.1.0
- [sm-a256n](sm-a256n/README.md) — Samsung Galaxy A25 5G (SM-A256N), Android 17
- [gmk87](gmk87/README.md) — ZUOYA GMK87 기계식 키보드 (VIA 키 매핑)
- [ct1102](ct1102/README.md) — KT 기가지니2 (CT1102, Android 5.1.1 계열)
- [ki1100](ki1100/README.md) — KT 기가지니3 (ki1100 추정, Android TV 11, HA 블루투스 스피커)
- [_shared](_shared/README.md) — 여러 장비 공용 파일 잔여(로그 전송·SDK 접두어). 공용 라이브러리는 [tools/shared](../tools/shared/README.md), 훅은 [tools/claude-hooks](../tools/claude-hooks/README.md)

## 사용 중단 장비 (참고용)

- [pi5](pi5/README.md) — Raspberry Pi 5 (8GB) + Hailo-8, RPi OS Desktop 64-bit

## Android 장비 디버깅 가능 여부

| 장비 | Android | USB 디버깅 | 무선 디버깅 |
|---|---|---|---|
| sm-t330 | 5.1.1 | O | X (Android 11 미만) |
| mi-pad-4 | 8.1.0 | O | X (Android 11 미만) |
| sm-a256n | 17 | O | O |
