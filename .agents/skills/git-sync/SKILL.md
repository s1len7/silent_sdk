---
name: git-sync
description: /git-sync 명령의 단계별 실행 절차 묶음(`/resolve-conflict`는 3단계 충돌 해결만 단독 실행). 상태 확인, 원격 최신화·병합, 충돌 해결, 브랜치 푸시·PR·CI 확인, (Muse 전용) VM 사본·스킬 대조, 보고 순서로 로컬과 원격 main을 수렴시킬 때 쓴다.
metadata:
  author: silent
  origin: custom
---

> 작성일: 2026-12-31 · 갱신일: 2027-01-03 · 기준 도구: git 2.47.3, GitHub CLI gh 2.102.0 · 검증 환경: Linux 컨테이너(git·gh 확인), 이번 갱신은 문서 검토만

# git-sync 단계 절차

로컬과 원격 `main`을 같은 상태로 수렴시키는 `/git-sync` 명령의 단계별 절차다. 원격이 앞서 있으면 따라잡고, 로컬이 앞서 있으면 올리되 `main` 직접 푸시는 금지하고 작업 브랜치에 푸시해 PR로 올리며, 양쪽이 갈렸으면 병합한다. 판단이 꼭 필요한 내용 충돌이 아닌 한 중간에 묻지 않고 끝까지 진행한다. 이 명령을 부른 것 자체가 동기화 지시이다. 현재 브랜치가 작업 브랜치이면 그 브랜치에 `origin/main`을 병합해 최신화하고, 앞선 커밋은 브랜치 푸시·PR로 올린다. 각 단계 절차의 정본은 아래 파일이며, 순서대로 연다. 규칙의 이유와 경계는 [git-and-repo.md](../../../.silent/rules/git-and-repo.md)가 정본이다.

| 순서 | 단계 | 문서 | 실행 조건 |
| --- | --- | --- | --- |
| 1 | 상태 확인 | [steps/git-state.md](steps/git-state.md) | 항상 (fetch 후 앞섬·뒤처짐, 미커밋 변경 확인) |
| 2 | 최신화·병합 | [steps/git-pull.md](steps/git-pull.md) | 병합 진행 중이면 건너뜀 |
| 3 | 충돌 해결 | [steps/git-resolve-conflict.md](steps/git-resolve-conflict.md) | 미병합 파일이 있을 때만 (`/resolve-conflict`는 이 단계만 실행) |
| 4 | 푸시와 CI 확인 | [steps/git-push-ci.md](steps/git-push-ci.md) | 앞선 커밋이 있을 때만 |
| 5 | VM 사본 최신화 | [steps/vm-repo-sync.md](steps/vm-repo-sync.md) | Muse 전용, 다른 에이전트는 건너뜀 |
| 6 | 스킬 대조 | [steps/skill-sync-check.md](steps/skill-sync-check.md) | Muse 전용, 다른 에이전트는 건너뜀 |
| 7 | 결과 보고 | [steps/git-report.md](steps/git-report.md) | 항상 |

- 각 단계 머리에는 안전 등급(읽기 전용, 범위 지정 편집, git), 전제, 다음 단계로 넘기는 값을 적는다.
- 새 명령어를 만들 때 기존 단계 파일로 조합할 수 있으면 먼저 조합하고, 없는 단계만 새 스킬로 만든다.
- `/resolve-conflict`는 진행 중인 병합 충돌만 해결하며 동기화 전체를 다시 돌리지 않는다. 해결 후 병합 커밋을 만들기 전에 확인받는다(단독 실행 시).
