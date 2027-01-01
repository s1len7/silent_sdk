> 이 파일의 규칙은 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (공통 규칙도 함께 읽고 따를 것)

## jetson-nano-b01 전용

- 대상: NVIDIA Jetson Nano B01 (ARM Cortex-A57, aarch64, RAM 4GB), JetPack 4.6.6 (Jetson Linux R32.7.6, Ubuntu 18.04).
- JetPack 4·Ubuntu 18.04는 지원이 끝났으므로 새 패키지·도구는 **Ubuntu 18.04 / aarch64 호환성**을 먼저 확인한다.
- A02 리비전과 하드웨어(카메라 커넥터 등)가 다르므로 **B01 기준**으로 작성한다.
- RAM 4GB이므로 무거운 상주 프로그램을 피한다.
- 공통 bash 모듈 형식은 [device-and-setup.md § Linux/bash 공통 모듈 규칙](../../docs/agent/rules/device-and-setup.md#4-전체-셋업-공통-동작-및-readme-형식)을 따른다.
