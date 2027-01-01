---
description: 로컬과 원격 main을 양방향으로 수렴시킨다 (따라잡기, 병합, 충돌 해결, 푸시, CI 확인까지 원샷)
---

# `/git-sync`

여기서 동기화는 로컬과 원격 `main`을 같은 상태로 수렴시키는 것이다. 원격이 앞서 있으면 따라잡고, 로컬이 앞서 있으면 올리되 `main` 직접 푸시는 금지하고 작업 브랜치에 푸시해 PR로 올리며, 양쪽이 갈렸으면 병합한다. 판단이 꼭 필요한 내용 충돌이 아닌 한 중간에 묻지 않고 끝까지 진행한다. 이 명령을 부른 것 자체가 동기화 지시이다.

[git-sync 스킬](../../../.agents/skills/git-sync/SKILL.md)의 아래 단계 파일을 순서대로 열어 실행한다. 단계 절차의 정본은 각 단계 파일이며, 이 파일은 조합만 정한다. 규칙의 이유와 경계는 [git-and-repo 규칙](../rules/git-and-repo.md)이 정본이다. 각 단계 머리에는 안전 등급(읽기 전용, 범위 지정 편집, git), 전제, 다음 단계로 넘기는 값을 적는다. 새 명령어를 만들 때 기존 단계 파일로 조합할 수 있으면 먼저 조합하고, 없는 단계만 새 스킬로 만든다.

1. [git-state](../../../.agents/skills/git-sync/steps/git-state.md): fetch 후 앞섬·뒤처짐과 미커밋 변경을 확인한다.
2. [git-pull](../../../.agents/skills/git-sync/steps/git-pull.md): 뒤처짐을 최신화하고, 갈렸으면 병합한다. 미커밋 변경이 들어오는 파일과 겹쳐도 멈추지 않고, 백업 후 치우고 병합한 뒤 되살린다. 이미 병합 진행 중이면 이 단계를 건너뛴다.
3. [git-resolve-conflict](../../../.agents/skills/git-sync/steps/git-resolve-conflict.md): 미병합 파일이 있을 때만 실행한다. 처음부터 병합 진행 중이었어도 마찬가지이다. 양쪽 보존이 되면 합치고, 내용 충돌이면 선택지를 제시하고 멈춘다.
4. [git-push-ci](../../../.agents/skills/git-sync/steps/git-push-ci.md): 앞선 커밋이 있을 때만 실행한다. 푸시하고 CI까지 확인한다.
5. [vm-repo-sync](../../../.agents/skills/git-sync/steps/vm-repo-sync.md): Muse가 실행할 때만 실행한다. VM 사본 `~/silent_sdk`를 원격 최신으로 맞춘다. 다른 에이전트는 건너뛴다.
6. [skill-sync-check](../../../.agents/skills/git-sync/steps/skill-sync-check.md): Muse가 실행할 때만 실행한다. VM 스킬과 정본 `.agents/skills/`를 대조해 한쪽에만 있는 것과 내용이 다른 것을 보고한다. 다른 에이전트는 건너뛴다.
7. [git-report](../../../.agents/skills/git-sync/steps/git-report.md): 결과를 보고한다.
