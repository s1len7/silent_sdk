> 이 파일의 규칙은 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (공통 규칙도 함께 읽고 따를 것)

## byt-t1 전용

- 대상: PEGATRON BYT-T1 (Pentium J2900, x86_64, RAM 최대 4GB), Ubuntu Server 24.04 LTS.
- 데스크탑 없는 저사양 서버이므로 GUI·autostart 대신 systemd 서비스로 구성하고, 무거운 상주 프로그램을 피한다.
- 공통 bash 모듈 형식은 [device-and-setup.md § Linux/bash 공통 모듈 규칙](../../docs/agent/rules/device-and-setup.md#4-전체-셋업-공통-동작-및-readme-형식)을 따른다 (`generic-ubuntu`의 `lib.sh`·`setup.sh` 방식과 동일).
