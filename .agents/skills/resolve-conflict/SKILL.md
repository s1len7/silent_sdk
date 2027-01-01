---
name: resolve-conflict
description: /resolve-conflict 별칭 — 진행 중인 병합 충돌만 해결한다. git-sync 스킬의 충돌 해결 단계를 따른다.
metadata:
  author: silent
  origin: custom
---

# `/resolve-conflict`

이미 걸려 있는 병합 충돌만 푼다. 동기화 전체를 다시 돌리지 않는다.

[`git-sync`](../git-sync/SKILL.md)의 [`git-resolve-conflict` 단계](../git-sync/steps/git-resolve-conflict.md)를 열어 그 절차대로 실행한다. 양쪽 보존이 되면 합치고, 내용 충돌이면 diff와 선택지를 제시하고 멈춘다. 해결 후 병합 커밋을 만들기 전에 확인받는다.
