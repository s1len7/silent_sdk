# byt-t1 전용 상세 절차 (how)

> 이 문서는 [devices/byt-t1/AGENTS.md](../../../devices/byt-t1/AGENTS.md)의 how 원문이다. 본문에는 what만 남기고, 해당 업무를 할 때만 이 문서를 연다. 충돌하면 AGENTS.md를 따른다.

---

> 이 파일의 규칙은 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (공통 규칙도 함께 읽고 따를 것)

## byt-t1 전용

- 대상: PEGATRON BYT-T1 (Intel Pentium J2900, x86_64, RAM 최대 4GB), Ubuntu Server 24.04 LTS
  - 데스크탑 환경이 없는 서버이므로 GUI나 자동실행(autostart) 대신 systemd 서비스로 구성할 것
  - 저사양이므로 상주 프로그램과 무거운 설치는 피할 것
- 기능 하나당 `scripts/setup_<기능>.sh` 모듈 하나로 만들고, README.md `## 기능` 아래에 `### <기능>` 섹션과 `- Setup: [scripts/setup_<기능>.sh](...)` 줄을 추가할 것
  - 새 모듈은 `setup.sh`의 `modules` 목록에 실행 순서에 맞게 한 줄 추가할 것 (와일드카드로 모아 실행하지 않음)
- 스크립트 공통 형식
  - `#!/usr/bin/env bash`, `set -euo pipefail`
  - 맨 앞에서 root 권한을 확인하고, 아니면 `sudo bash $0` 안내 후 종료
  - 사용자 파일은 `$SUDO_USER`의 홈에 만들고 `chown`할 것
  - 여러 번 실행해도 결과가 같게 만들 것
  - 맨 앞에서 이미 설정돼 있는지 확인하고 그렇다면 메시지 출력 후 종료 코드 3으로 끝낼 것 (generic-ubuntu의 `scripts/lib.sh`, `setup.sh`와 같은 방식: 실패해도 다음 모듈 진행, OK/SKIP/FAIL 요약, 로그는 저장소 `logs/`)
    - README 해당 기능에 `다시 실행 시:` 줄로 확인 기준을 적을 것
  - 패키지는 `apt-get`으로 설치하고 대화형 질문이 뜨지 않게 할 것 (`DEBIAN_FRONTEND=noninteractive`)
