---
description: 진행 중인 병합 충돌만 해결한다
---

# `/resolve-conflict`

이미 걸려 있는 병합 충돌만 푼다. 동기화 전체를 다시 돌리지 않는다.

[git-resolve-conflict](../../../.agents/skills/git-sync/steps/git-resolve-conflict.md) 스킬을 열어 그 절차대로 실행한다. 양쪽 보존이 되면 합치고, 내용 충돌이면 diff와 선택지를 제시하고 멈춘다. 해결 후 병합 커밋을 만들기 전에 확인받는다.
