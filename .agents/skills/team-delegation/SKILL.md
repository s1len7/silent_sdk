---
name: team-delegation
description: 지시문을 누락·왜곡 없이 다듬어 다른 에이전트에 1왕복 위임 프롬프트로 넘기고(`/delegate-prompt`), 팀원 → 부팀장 → 팀장 → 지시자 순으로 보고를 취합·교차검증할 때 쓴다.
metadata:
  author: silent
  origin: custom
---

# 위임과 조직 보고

| 문서 | 쓰는 때 |
| --- | --- |
| [references/prompt-trim-and-delegate.md](references/prompt-trim-and-delegate.md) | 지시자의 자연어 지시문을 누락·왜곡 없이 다듬어(trim) 검토받은 뒤, 다른 에이전트에게 토큰 최소화(1왕복 묶기) 위임 프롬프트로 넘길 때 |
| [references/org-reporting.md](references/org-reporting.md) | 다중 에이전트 업무에서 팀원 → 부팀장 → 팀장 → silent님 순으로 보고를 취합·교차검증할 때 |

- 보고 형식·실행 경로 기준은 [reporting-and-writing.md](../../../docs/agent/rules/reporting-and-writing.md), CLI 팀원 공용 업무지침은 [team-member-guide.md](../../../docs/agent/rules/team-member-guide.md), 직책-담당 매핑 정본은 [org-chart.md](../../../docs/architecture/org-chart.md)를 따른다.

## `/delegate-prompt`

[references/prompt-trim-and-delegate.md](references/prompt-trim-and-delegate.md) 템플릿에 따라 복붙용 1왕복 위임 프롬프트를 작성한다.

- **형식**: `Objective` / `How` / `How to report` 3단 (금지 문구 중복 금지)
- 비밀값·실 토큰·절대 사용자 경로를 넣지 않고, 동적 테스트 위임이면 `git pull` + 서비스 종료·재시작을 포함한다.

## 병렬 파견 (독립 문제)

- 독립 문제 도메인이 2개 이상이면(서로 다른 파일·서브시스템·원인이고 공유 상태나 순차 의존이 없음) 같은 응답에서 한꺼번에 병렬로 파견한다. 관련 있는 실패(하나를 고치면 다른 것도 풀릴 수 있음)는 한 에이전트에 묶는다.
- 에이전트마다 범위(한 파일·한 서브시스템), 제약(다른 코드는 건드리지 않음), 기대 출력(원인과 수정 요약)을 명시한다. 내 세션 맥락을 물려주지 말고 필요한 오류 메시지·테스트 이름·경로를 프롬프트에 직접 넣는다.
- 돌아온 요약을 하나씩 읽어 같은 파일을 함께 고쳤는지 충돌을 확인하고, 전체 테스트 스위트를 돌려 함께 맞는지 본다.
- 무엇이 깨졌는지 아직 모르는 탐색적 디버깅이나 같은 파일·자원을 함께 쓰는 작업은 병렬로 보내지 않는다.
