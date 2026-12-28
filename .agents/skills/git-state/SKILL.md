---
name: git-state
description: /git-sync 명령어의 첫 단계로만 사용. fetch 후 앞섬·뒤처짐, 미커밋·스테이징·미병합 변경을 확인하는 절차.
metadata:
  author: silent
  origin: custom
---

# git 상태 확인

> 안전 등급: 읽기 전용 + fetch
> 전제: 저장소 루트에서 실행한다.
> 넘기는 값: 앞섬·뒤처짐 개수, 미커밋 변경 목록, 스테이징 목록, 미병합 파일 목록, 다른 방·다른 작업 변경 여부

1. 현재 브랜치가 `main`인지 확인한다. 아니면 멈추고 보고한다.
2. `git fetch origin main`으로 원격을 최신화한다.
3. `git rev-list --left-right --count HEAD...origin/main`으로 앞섬·뒤처짐을 확인한다.
4. `git status --short --branch`로 스테이징·미스테이징·새 파일을 확인한다.
5. 미커밋 변경 중 다른 방·다른 작업의 것으로 보이는 것은 따로 표시하고 건드리지 않는다.
6. 병합이 진행 중인지(`git diff --name-only --diff-filter=U`가 비어 있지 않은지) 확인한다. 진행 중이면 다음 단계를 건너뛰고 `git-resolve-conflict` 스킬로 바로 간다.
