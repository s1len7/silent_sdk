---
description: 최근 실패한 GitHub Actions CI 로그의 핵심 원인만 짧게 요약한다
---

# `/ci`

[.agents/skills/github-control/SKILL.md](../../../.agents/skills/github-control/SKILL.md) 우선순위와 [.agents/skills/ci-debug/SKILL.md](../../../.agents/skills/ci-debug/SKILL.md) 절차에 따라 실패한 워크플로 로그를 조회한다.

- 실패 run·job 이름, 실패 단계, 핵심 에러 **5줄 이내**, 이번 변경과의 관련 여부(`유관 / 무관`)를 보고한다.
- 승인 전에는 `.github/workflows/`나 코드를 임의로 수정하지 않는다.
- 푸시 직후 확인이면 해당 커밋의 워크플로가 끝날 때까지 기다렸다가 성공·실패를 구분해 보고한다. 실패가 이번 변경과 무관한 기존 실패인지 함께 밝힌다.
