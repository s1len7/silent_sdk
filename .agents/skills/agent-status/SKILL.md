---
name: agent-status
description: 전 에이전트의 온라인 상태와 사용량·회복 시점을 한 표로 보여 준다 (`/agent-status`).
metadata:
  author: silent
  origin: custom
---

# `/agent-status`

에이전트 전원의 상태를 한 번에 확인해 표로 보고한다. 읽기 전용이다.

1. 대상: Discord 봇 전원, Slack 에이전트, 장비별 CLI 에이전트(desktop·NAS·Oracle·samsung). 목록 정본은 [조직도](../../../docs/architecture/org-chart.md)와 [에이전트 프로파일](../../../docs/architecture/agent-profiles.md)이다.
2. 에이전트마다 온라인 여부, 마지막 응답 시각, 사용량 소진 여부와 회복 예정 시각을 확인한다. 확인 못 한 항목은 `미확인`으로 표시하고 추정하지 않는다.
3. 오프라인이면 사유를 구분한다: 프로세스 없음, 사용량 소진, 네트워크, 미확인.
4. 보고 형식: 표 한 장(에이전트, 상태, 사유·회복 시각) 뒤에 지금 쓸 수 있는 에이전트와 종료일이 가까운 순서를 한 줄로 붙인다.
