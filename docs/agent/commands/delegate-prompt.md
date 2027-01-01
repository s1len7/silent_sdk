---
description: 자연어 지시문을 Objective / How / How to report 위임 프롬프트로 다듬는다
---

# `/delegate-prompt`

[.agents/skills/team-delegation/references/prompt-trim-and-delegate.md](../../../.agents/skills/team-delegation/references/prompt-trim-and-delegate.md) 템플릿에 따라 복붙용 1왕복 위임 프롬프트를 작성한다.

- **형식**: `Objective` / `How` / `How to report` 3단 (금지 문구 중복 금지)
- 비밀값·실 토큰·절대 사용자 경로를 넣지 않고, 동적 테스트 위임이면 `git pull` + 서비스 종료·재시작을 포함한다.
