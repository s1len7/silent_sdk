# generic-ubuntu 전용 상세 절차 (how)

> 이 문서는 [devices/generic-ubuntu/AGENTS.md](../../../devices/generic-ubuntu/AGENTS.md)의 how 원문이다. 본문에는 what만 남기고, 해당 업무를 할 때만 이 문서를 연다. 충돌하면 AGENTS.md를 따른다.

---

> 이 파일의 규칙은 [공통 규칙](../../AGENTS.md)에 더해 적용됨 (공통 규칙도 함께 읽고 따를 것)

## generic-ubuntu 전용

- 대상: Ubuntu/Debian 계열 일반 PC (사용 사례: 빌려 쓰는 PC, 잠깐 쓰는 장비, 저사양 장비의 최소 설치, 내 장비의 최소 설치), bash
- sudo 권한이 없을 수 있으므로 사용자 범위 설치를 우선하고, 도구에 필요한 최소한만 설정할 것
- 모듈은 `devices/generic-ubuntu/scripts/`에 `setup_*.sh` 형태로 둘 것
- 새 모듈은 `devices/generic-ubuntu/setup.sh`의 `modules` 배열에 순서대로 추가하고, `devices/generic-ubuntu/README.md`에도 해당 기능 섹션을 추가할 것
- 스크립트 형식: `#!/usr/bin/env bash`, `set -euo pipefail`. 필요 시에만 `sudo` 사용, 가능하면 사용자 범위 우선
- 공통 함수는 `scripts/lib.sh` 사용. 이미 설정돼 있으면 `skip_done "<메시지>"`로 종료 코드 3 반환
- 사용자 범위 설치 우선. PATH/프로필 변경이 필요하면 사용자에게 확인할 것
- 최소 도구: git, Visual Studio Code, OpenCode CLI. 일반 PC에서 한글 타이핑이 필요할 수 있으므로 `setup_korean_input`(ibus-hangul) 포함
- 다른 장비 폴더는 수정하지 말 것

