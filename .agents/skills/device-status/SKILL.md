---
name: device-status
description: 전 장비의 접속·부하·핵심 프로세스 상태를 한 표로 보여 준다 (`/device-status`).
metadata:
  author: silent
  origin: custom
---

# `/device-status`

장비 전원의 상태를 한 번에 확인해 표로 보고한다. 읽기 전용이며, 화면·포커스를 건드리지 않는다.

1. 대상: desktop, silent-nas, silent-oracle-1, samsung-550xda, 그 밖에 `devices/`에 등록된 장비. 접속은 내부망 우선, 실패 시 Tailscale이다.
2. 장비마다 SSH 접속 여부, 부팅 후 경과 시간, CPU·메모리·디스크 사용률, 핵심 프로세스(장비 README 기능 목록 기준) 생존을 확인한다.
3. 접속 실패 시 장비 문제로 단정하지 않는다. 접속 경로(프록시·설정 링크)부터 확인하고, 확인 못 한 항목은 `미확인`으로 표시한다.
4. 보고 형식: 표 한 장(장비, 접속, 부하, 이상 항목) 뒤에 이상이 있는 장비만 한 줄씩 덧붙인다.
